"""Detección de datos personales y registro de reemplazos consistentes.

El registro asigna a cada persona o dato una etiqueta estable ([PERSONA 1], [CÉDULA 2]...)
y reconoce sus variantes («Juan Pérez Mora», «JUAN PÉREZ MORA», «señor Pérez»), de modo que el
texto anonimizado conserve quién hizo qué.
"""
from __future__ import annotations

import dataclasses
import logging
import re
import unicodedata
from dataclasses import dataclass, field

from .nombres import (APELLIDO_PALABRA_COMUN, APELLIDOS, LUGARES, NO_NOMBRE, NOMBRES_PILA, ROLES, TRATAMIENTOS)

log = logging.getLogger(__name__)

TIPOS = {
    "PERSONA": "PERSONA", "CEDULA": "CÉDULA", "CED_JURIDICA": "CÉD. JURÍDICA", "DIMEX": "DIMEX",
    "PASAPORTE": "PASAPORTE", "TELEFONO": "TELÉFONO", "CORREO": "CORREO", "CUENTA": "CUENTA",
    "TARJETA": "TARJETA", "FINCA": "FINCA", "PLANO": "PLANO", "PLACA": "PLACA",
    "DIRECCION": "DIRECCIÓN", "FECHA_NAC": "FECHA NAC.", "SEGURO_SOCIAL": "SEGURO SOCIAL",
    "SALUD": "DATO DE SALUD", "SENSIBLE": "DATO SENSIBLE", "EDAD_MENOR": "EDAD", "EDUCATIVO": "CENTRO EDUCATIVO", "GRADO": "GRADO ESCOLAR",
    "EXPEDIENTE": "EXPEDIENTE", "IDENTIFICADOR": "NÚMERO", "EDAD": "EDAD", "RED_SOCIAL": "RED SOCIAL",
    "CARGO": "CARGO", "DEPENDENCIA": "DEPENDENCIA", "LUGAR": "LUGAR", "FECHA": "FECHA", "OFICIO": "OFICIO",
    "DATO": "DATO",
}
NUMERICOS = {"CEDULA", "CED_JURIDICA", "DIMEX", "TELEFONO", "CUENTA", "TARJETA", "SEGURO_SOCIAL", "IDENTIFICADOR"}
NO_SOLO = {"rosa", "luz", "paz", "gloria", "dolores", "mercedes", "victoria", "consuelo", "concepcion",
           "rocio", "rosario", "flor", "reina", "aurora", "alba", "esperanza", "angeles", "cruz",
           "soledad", "blanca", "clara", "america", "guadalupe", "angel", "jesus", "salvador", "pilar",
           "amparo", "reyes", "santos", "milagros", "estrella", "iris", "eva", "ana"}
PARTICULAS = {"de", "del", "la", "los", "las", "y", "du", "des", "van", "von", "da", "di"}


def normalizar(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin_tildes.lower()).strip()


def solo_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def _sin_cero(digitos: str) -> str:
    """«0603080824» y «603080824» son la misma cédula."""
    return digitos[1:] if len(digitos) == 10 and digitos.startswith("0") else digitos


def es_numerico(tipo: str, texto: str) -> bool:
    """Un dato numérico se reconoce por sus dígitos, con cualquier separador (y un prefijo de país opcional)."""
    return (tipo in NUMERICOS and len(solo_digitos(texto)) >= 6
            and re.fullmatch(r"(?:[A-Za-z]{2}\s?)?[\d\s.()+/-]+", texto.strip()) is not None)


_ACENTOS = {"a": "aáàäâ", "e": "eéèëê", "i": "iíìïî", "o": "oóòöô", "u": "uúùüû", "n": "nñ", "c": "cç", "y": "yÿ"}


def _patron_flexible(variante: str, numerico: bool, mayusculas: bool = True) -> str:
    """Patrón que tolera tildes, mayúsculas y separadores distintos de la misma variante."""
    if numerico:
        return r"\(?" + r"[\s.\-()/]{0,3}".join(re.escape(d) for d in solo_digitos(variante))
    partes = []
    for c in variante:
        base = normalizar(c) if c.strip() else " "
        if c.isspace():
            partes.append(r"\s+")
        elif base in _ACENTOS:
            letras = _ACENTOS[base]
            if c.isupper():
                letras = letras.upper()
            partes.append("[" + letras + (letras.upper() if mayusculas else "") + "]")
        else:
            partes.append(re.escape(c))
    return "".join(partes)


@dataclass
class Entidad:
    tipo: str
    valor: str
    etiqueta: str = ""
    variantes: set = field(default_factory=set)
    sueltas: set = field(default_factory=set)  # variantes de una sola palabra: se exigen con mayúscula
    conteo: int = 0
    activo: bool = True
    manual: bool = False
    tokens: tuple = ()
    exacta: bool = False  # se busca respetando minúsculas (términos de salud, origen, religión...)
    dudoso: bool = False  # lo propuso la búsqueda profunda: conviene revisarlo

    @property
    def nombre_tipo(self) -> str:
        return TIPOS.get(self.tipo, self.tipo)


RX_TITULO = re.compile(r"\b(?:Ley|Leyes|Convenci[óo]n|Reglamento|Decreto|Pol[íi]tica\s+Nacional|Programa|Consejo|"
                       r"Comisi[óo]n|Cl[íi]nica|Hospital|Asociaci[óo]n|Fundaci[óo]n|Instituto|D[íi]a\s+(?:Mundial|Nacional|"
                       r"Internacional)|Protocolo|Act|Loi)\b[^.;:\n()]*$")


class Registro:
    """Conjunto de entidades de un caso. Se comparte entre todos los archivos de un lote."""

    def __init__(self, estilo: str = "etiqueta", excluidos: set | None = None, idioma: str = "es"):
        self.estilo = estilo
        self.idioma = idioma  # idioma de las etiquetas: [PERSONA 1], [PERSON 1], [PERSONNE 1]
        self.entidades: list[Entidad] = []
        self.excluidos = {normalizar(x) for x in (excluidos or set())}
        self._clave: dict[tuple, Entidad] = {}
        self._compilado = None
        self.expedientes_vistos: set[str] = set()
        self.tachar_imagenes = False  # logos, sellos y membretes (se enciende con la búsqueda profunda)

    # ---------- alta de entidades ----------
    def _clave_de(self, tipo: str, texto: str) -> tuple:
        if es_numerico(tipo, texto):
            return (tipo, _sin_cero(solo_digitos(texto)) if tipo == "CEDULA" else solo_digitos(texto))
        if tipo == "CORREO":
            # el mismo correo leído por OCR con la arroba confundida («juancpOgmail.com») es el mismo dato
            return (tipo, re.sub(r"\s?[@©®qo0]?\s?(?=(?:gmail|hotmail|yahoo|outlook|live|icloud|proton|racsa|ice)\.)",
                                 "@", texto.lower(), count=1))
        return (tipo, normalizar(texto))

    def excluido(self, texto: str) -> bool:
        n = normalizar(texto)
        return n in self.excluidos or any(e and e in n for e in self.excluidos if len(e) > 3 and " " in e)

    def agregar(self, tipo: str, texto: str, manual: bool = False, exacto: bool = False) -> Entidad | None:
        texto = texto.strip(" \t\n,;:.()[]\"'«»")
        if not texto or (self.excluido(texto) and not manual):
            return None
        if tipo == "PERSONA":
            return self.agregar_persona(texto, manual)
        clave = self._clave_de(tipo, texto)
        if not clave[1]:
            return None
        ent = self._clave.get(clave)
        if ent is None:
            ent = Entidad(tipo=tipo, valor=texto, manual=manual, exacta=exacto and not manual)
            self.entidades.append(ent)
            self._clave[clave] = ent
            self._etiquetar(ent)
        ent.variantes.add(texto)
        self._compilado = None
        return ent

    def agregar_persona(self, nombre: str, manual: bool = False) -> Entidad | None:
        nombre = re.sub(r"\s+", " ", nombre).strip()
        tokens = tuple(t for t in normalizar(nombre).split() if t not in PARTICULAS)
        if not tokens:
            return None
        if len(tokens) == 1 and not manual:
            # Un apellido suelto («señor Pérez») se une a la persona que ya lo tenga.
            dueños = [e for e in self._personas() if tokens[0] in e.tokens]
            if len(dueños) == 1:
                dueños[0].sueltas.add(nombre)
                self._compilado = None
                return dueños[0]
        conjunto = set(tokens)
        candidatas = [e for e in self._personas() if set(e.tokens) == conjunto]
        if not candidatas:
            candidatas = [e for e in self._personas()
                          if len(conjunto & set(e.tokens)) >= min(2, len(tokens))
                          and (conjunto <= set(e.tokens) or set(e.tokens) <= conjunto)]
            if len(candidatas) > 1 and all(set(e.tokens) <= conjunto for e in candidatas):
                candidatas = [max(candidatas, key=lambda e: len(e.tokens))]
        if candidatas and (len(candidatas) == 1 or set(candidatas[0].tokens) == conjunto):
            ent = candidatas[0]
            if len(tokens) > len(ent.tokens):
                ent.valor, ent.tokens = nombre, tokens
                if self.estilo == "iniciales":
                    self._etiquetar(ent, renumerar=False)
        else:
            ent = Entidad(tipo="PERSONA", valor=nombre, tokens=tokens, manual=manual)
            self.entidades.append(ent)
            self._etiquetar(ent)
        (ent.sueltas if len(tokens) == 1 else ent.variantes).add(nombre)
        self._compilado = None
        return ent

    def _personas(self) -> list[Entidad]:
        return [e for e in self.entidades if e.tipo == "PERSONA"]

    # ---------- etiquetas ----------
    def _etiquetar(self, ent: Entidad, renumerar: bool = True) -> None:
        mismo_tipo = [e for e in self.entidades if e.tipo == ent.tipo]
        n = mismo_tipo.index(ent) + 1
        if ent.tipo == "PERSONA" and self.estilo == "iniciales":
            ini = ".".join(t[0].upper() for t in ent.tokens) + "."
            usadas = {e.etiqueta for e in mismo_tipo if e is not ent}
            ent.etiqueta = ini if ini not in usadas else f"{ini[:-1]}{n}."
        elif ent.tipo == "PERSONA" and self.estilo == "letras":
            ent.etiqueta = {"en": "Person ", "fr": "Personne "}.get(self.idioma, "Persona ") + _letras(n)
        else:
            from .mensajes import TIPOS_TRADUCIDOS
            nombre = TIPOS_TRADUCIDOS.get(self.idioma, {}).get(ent.tipo, ent.nombre_tipo)
            ent.etiqueta = f"[{nombre} {n}]"

    def cambiar_estilo(self, estilo: str, idioma: str | None = None) -> None:
        self.estilo = estilo
        self.idioma = idioma or self.idioma
        for e in self.entidades:
            self._etiquetar(e)
        self._compilado = None

    def completar_variantes(self) -> None:
        """Agrega formas abreviadas de cada nombre («Pérez Mora», «Juan Pérez», «Pérez»)."""
        personas = self._personas()
        cuenta_tok: dict[str, int] = {}
        for p in personas:
            for t in set(p.tokens):
                cuenta_tok[t] = cuenta_tok.get(t, 0) + 1
        for p in personas:
            palabras = _palabras_nombre(p.valor)
            if len(palabras) < 2:
                continue
            pila, apellidos = (palabras[:-2], palabras[-2:]) if len(palabras) >= 3 else (palabras[:1], palabras[1:])
            if len(apellidos) == 2:
                p.variantes.add(" ".join(apellidos))
            if pila:
                p.variantes.add(f"{pila[0]} {apellidos[0]}")
                p.variantes.add(" ".join(pila + apellidos[:1]))
            sueltas = [apellidos[0]] + pila[:1]
            ultimo = normalizar(apellidos[-1].split()[-1])
            if len(apellidos) > 1 and ultimo not in APELLIDO_PALABRA_COMUN and ultimo not in LUGARES:
                sueltas.append(apellidos[-1])
            for palabra in sueltas:
                n = normalizar(palabra)
                ultima = normalizar(palabra.split()[-1])
                if (cuenta_tok.get(ultima, 0) == 1 and len(ultima) >= 3 and n not in NO_NOMBRE
                        and ultima not in NO_SOLO):
                    p.sueltas.add(palabra)
        self._compilado = None

    # ---------- búsqueda ----------
    def _compilar(self):
        if self._compilado is not None:
            return self._compilado
        mapa: dict[str, Entidad] = {}
        multi, numer, sueltas, exactas = [], [], [], []
        for e in self.entidades:
            if not e.activo:
                continue
            for v in e.variantes:
                d = solo_digitos(v)
                if es_numerico(e.tipo, v):
                    mapa["#" + _sin_cero(d)] = e
                    prefijo = re.match(r"[A-Za-z]+\s?", v)
                    # una cédula puede escribirse con o sin el cero inicial («06-0308-0824» o «6-0308-0824»)
                    cero = "0?" if e.tipo == "CEDULA" else ""
                    numer.append((f"(?:{re.escape(prefijo.group(0).strip())}\\s?)?" if prefijo else "")
                                 + cero + _patron_flexible(_sin_cero(d) if cero else v, True))
                elif normalizar(v):
                    mapa[normalizar(v)] = e
                    if e.exacta:
                        exactas.append(_patron_flexible(v, False, mayusculas=False))
                    else:
                        multi.append(_patron_flexible(v, False))
            for v in e.sueltas:
                mapa[normalizar(v)] = e
                cap = v[:1].upper() + v[1:]
                sueltas.extend({_patron_flexible(cap, False), _patron_flexible(v.upper(), False)})
        orden = lambda lista: sorted(set(lista), key=len, reverse=True)
        bloques = []
        if multi:
            bloques.append(re.compile(r"(?<!\w)(?:" + "|".join(orden(multi)) + r")(?!\w)", re.I))
        if numer:
            bloques.append(re.compile(r"(?<![\d\w])(?:" + "|".join(orden(numer)) + r")(?![\d\w])"))
        if exactas:
            bloques.append(re.compile(r"(?<![\w])(?:" + "|".join(orden(exactas)) + r")(?![\w])"))
        if sueltas:
            bloques.append(re.compile(r"(?<!San )(?<!Santa )(?<!Santo )(?<!\w)(?:" + "|".join(orden(sueltas))
                                      + r")(?!\w)"))
        self._compilado = (bloques, mapa)
        return self._compilado

    def encontrar(self, texto: str) -> list[tuple[int, int, Entidad]]:
        bloques, mapa = self._compilar()
        hallados = []
        for rx in bloques:
            for m in rx.finditer(texto):
                frag = m.group(0)
                ent = mapa.get("#" + _sin_cero(solo_digitos(frag))) or mapa.get(normalizar(frag))
                if ent is not None:
                    hallados.append((m.start(), m.end(), ent))
        # un término de salud o sensible dentro del título de una ley o institución no es un dato de nadie
        hallados = [h for h in hallados if not (h[2].exacta and RX_TITULO.search(texto[max(0, h[0] - 80):h[0]]))]
        hallados.sort(key=lambda h: (h[0], -(h[1] - h[0])))
        elegidos, fin = [], -1
        for h in hallados:
            if h[0] >= fin:
                elegidos.append(h)
                fin = h[1]
        return elegidos

    def reemplazar(self, texto: str, contar: bool = False) -> str:
        partes, pos = [], 0
        for s, e, ent in self.encontrar(texto):
            partes.append(texto[pos:s])
            partes.append(ent.etiqueta)
            pos = e
            if contar:
                ent.conteo += 1
        partes.append(texto[pos:])
        return "".join(partes)

    def buscar(self, ent: Entidad, texto: str) -> list[tuple[int, int]]:
        """Dónde aparece una entidad (aunque esté desmarcada): para mostrarla en su contexto."""
        solo = Registro(self.estilo, idioma=self.idioma)
        copia = dataclasses.replace(ent, activo=True, variantes=set(ent.variantes), sueltas=set(ent.sueltas))
        solo.entidades = [copia]
        return [(s, e) for s, e, _ in solo.encontrar(texto)]

    def ordenar_por_aparicion(self, texto: str) -> None:
        """Numera las etiquetas en el orden en que cada dato aparece por primera vez en el lote."""
        primera: dict[int, int] = {}
        for s, _e, ent in self.encontrar(texto):
            primera.setdefault(id(ent), s)
        self.entidades.sort(key=lambda e: primera.get(id(e), len(texto)))
        for e in self.entidades:
            self._etiquetar(e)
        self._compilado = None

    def activar(self, ent: Entidad, valor: bool) -> None:
        ent.activo = valor
        self._compilado = None

    def activas(self) -> list[Entidad]:
        return [e for e in self.entidades if e.activo]


RX_ETIQUETA = re.compile(r"\[[^\[\]\n]{1,40}\]")


def sin_etiquetas(texto: str) -> str:
    """Borra las etiquetas ya puestas («[CÉDULA 1]») antes de buscar restos: su texto no es un dato."""
    return RX_ETIQUETA.sub(lambda m: " " * len(m.group(0)), texto)


def _letras(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _palabras_nombre(nombre: str) -> list[str]:
    """Separa un nombre en palabras, uniendo partículas al apellido que sigue («de la Cruz»)."""
    palabras, pendiente = [], []
    for w in nombre.split():
        if normalizar(w) in PARTICULAS:
            pendiente.append(w)
        else:
            palabras.append(" ".join(pendiente + [w]))
            pendiente = []
    return palabras


# =====================================================================
# Detección
# =====================================================================
_NUM_PALABRAS = set("""cero uno una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce
quince veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa cien ciento doscientos doscientas
trescientos trescientas cuatrocientos cuatrocientas quinientos quinientas seiscientos seiscientas
setecientos setecientas ochocientos ochocientas novecientos novecientas mil y guion""".split())

_N = r"(?:n[úu]mero|n\.?\s?[°ºo]\.?|no\.)"
PATRONES = [
    ("CORREO", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    # correos que el OCR leyó con la arroba cambiada por otra letra o símbolo
    ("CORREO", re.compile(r"(?i)\b[\w.+-]{2,}?\s?[©®QO0a]\s?(?:gmail|hotmail|yahoo|outlook|live|icloud|proton(?:mail)?|"
                          r"racsa|ice|poder-judicial|pgr|cgr|msj)\.(?:com|net|org|go\.cr|co\.cr|cr)\b")),
    ("CUENTA", re.compile(r"\bCR\s?\d{2}(?:[ -]?\d){18}\b")),
    ("TARJETA", re.compile(r"(?<![\d-])(?:\d{4}[ -]?){3}\d{4}(?![\d-])")),
    ("CED_JURIDICA", re.compile(r"(?<![\w-])3[- ]?\d{3}[- ]?\d{6}(?![\w-])")),
    ("CEDULA", re.compile(r"(?<![\w-])0?[1-9][- ]?\d{4}[- ]?\d{4}(?![\w-])")),
    ("CEDULA", re.compile(r"(?i:c[ée]d(?:ula|\.)?(?:\s+de\s+identidad)?(?:\s+" + _N + r")?\s*:?\s*)"
                          r"(?P<v>[1-9]-\d{3}-\d{3})(?![\w-])")),
    # tras la palabra «cédula», cualquier número con guiones: tolera dígitos de más o de menos que deja el OCR
    ("CEDULA", re.compile(r"(?i:c[ée]d(?:ula|\.)?(?:\s+de\s+identidad)?(?:\s+" + _N + r")?\s*:?\s*)"
                          r"(?P<v>\d{1,2}[- ]\d{3,5}[- ]\d{3,5})(?![\w-])")),
    ("CUENTA", re.compile(r"(?i:cuenta(?:\s+(?:cliente|corriente|de ahorros|bancaria|iban))*(?:\s+" + _N
                          + r")?\s*:?\s*)(?P<v>\d[\d -]{9,24}\d)")),
    ("CUENTA", re.compile(r"\b(?:FR|BE|ES|DE|IT|CH|LU|GB|PT|NL|AT|IE|MC)\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")),
    ("SEGURO_SOCIAL", re.compile(r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])")),
    ("SEGURO_SOCIAL", re.compile(r"(?<![\w])[12][ ]?\d{2}[ ]?(?:0[1-9]|1[0-2])[ ]?(?:\d{2}|2A|2B)[ ]?\d{3}[ ]?\d{3}"
                                 r"(?:[ ]?\d{2})?(?![\w])")),
    ("TELEFONO", re.compile(r"(?<![\w+])\+(?:33|32|41|1|34|44|49|39|52|57|505|506|507|502|503|504)[\s.-]?"
                            r"(?:\(?\d{1,4}\)?[\s.-]?){2,5}\d{2,4}(?![\w])")),
    ("TELEFONO", re.compile(r"(?<![\w.,/-])0[1-9](?:[ .-]?\d{2}){4}(?![\w-])")),
    ("TELEFONO", re.compile(r"(?<![\w-])(?:\(\d{3}\)\s?|\d{3}[-.])\d{3}[-.]\d{4}(?![\w-])")),
    # cédula dentro del certificado de firma digital: «CPF-06-0308-0824» (física) y «CPJ-3-101-123456» (jurídica)
    ("CEDULA", re.compile(r"(?<![\w-])CPF-(?P<v>\d{2}-\d{4}-\d{4})(?![\w-])")),
    ("CED_JURIDICA", re.compile(r"(?<![\w-])CPJ-(?P<v>\d-\d{3}-\d{6})(?![\w-])")),
    ("TELEFONO", re.compile(r"(?<![\w.,/-])(?:\+?506[ -]?)?[24-8]\d{3}[ -]?\d{4}(?![\w-]|[.,]\d)")),
    ("PASAPORTE", re.compile(r"(?i:(?:pasaporte|passport|passeport)(?:\s+(?:" + _N[3:-1] + r"|no\.?|number|num[ée]ro|n°))?"
                             r"\s*:?\s*)(?P<v>[A-Z0-9]{6,12})\b")),
    ("FECHA_NAC", re.compile(r"(?i:(?:nacid[oa]|fecha de nacimiento|naci[óo]|born(?:\s+on)?|date of birth|d\.?o\.?b\.?|"
                             r"n[ée]e?\s+le|date de naissance)\s*:?\s+(?:el\s+)?(?:d[íi]a\s+)?)"
                             r"(?P<v>\d{1,2}(?:er)?(?:\s+de\s+[a-záéíóú]+\s+de(?:l)?\s+\d{4}|\s+[A-Za-zéû]+\s+\d{4}|"
                             r"[/.-]\d{1,2}[/.-]\d{2,4})|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4})")),
]
CONTEXTUALES = [
    ("PLANO", r"plano|catastr", re.compile(r"\b[A-Z]{1,2}-\d{3,8}-\d{4}\b")),
    ("DIMEX", r"dimex|residencia|extranjer|migratori", re.compile(r"(?<!\d)\d{11,12}(?!\d)")),
    ("FINCA", r"finca|folio real|matr[íi]cula", re.compile(r"(?<![\w-])\d{1,2}-?\d{5,7}(?:-\d{3})?(?![\w-])")),
    ("PLACA", r"placa|veh[íi]culo|automotor|motocicleta|autom[óo]vil",
     re.compile(r"\b(?:[A-Z]{3}[- ]?\d{3}|[A-Z]{1,2}[- ]\d{3,6}|\d{6})\b")),
]
RX_CED_LETRAS = re.compile(r"(?i)c[ée]dula(?:\s+de\s+identidad)?(?:\s+" + _N + r")?\s*:?\s*"
                           r"(?P<v>[a-záéíóúñ]+(?:[\s-]+[a-záéíóúñ]+){2,25})")
DISPARADOR_DIR = re.compile(r"(?i)\b(?:domiciliad[oa]s?\s+en|vecin[oa]s?\s+de|resid(?:e|ente)s?\s+en|"
                            r"con\s+domicilio\s+en|direcci[óo]n(?:\s+exacta)?(?:\s+de\s+(?:habitaci[óo]n|domicilio))?"
                            r"\s*:|ubicad[oa]\s+en|habita\s+en|vive\s+en|resid(?:ing|es)\s+at|domiciled\s+at|living\s+at|"
                            r"address\s*:|demeurant(?:\s+(?:au|à|a))?|domicili[ée]e?s?\s+(?:au|à|a)|r[ée]sidant\s+(?:au|à|a)|"
                            r"adresse\s*:)\s+")
FIN_DIR = re.compile(r"(?i);|\.(?=\s+[A-ZÁÉÍÓÚ]|\s*$)|\n|,\s*(?=(?:portador|c[ée]dula|con\s+c[ée]dula|mayor|casad|"
                     r"solter|divorc|viud|uni[óo]n|profesi|abogad|comerciante|ama\s+de|estudiante|"
                     r"oficinista|quien|el\s+cual|la\s+cual|en\s+su\s+condici|tel[ée]fono|correo|y\s+no|domiciliad|"
                     r"resid|con\s+domicilio|vecin|born|n[ée]e?\s|phone|telephone|t[ée]l[ée]phone|e-?mail|who|qui))")
DETALLE_DIR = re.compile(r"(?i)\b(?:metros|mts|casa|apartamento|apto|condominio|residencial|urbanizaci|barrio|"
                         r"calle|avenida|frente|costado|contiguo|diagonal|lote|km|kil[óo]metro|n[úu]mero|"
                         r"esquina|edificio|torre|piso|street|st|avenue|ave|road|rd|boulevard|blvd|apt|apartment|suite|"
                         r"floor|lane|drive|rue|bd|chemin|all[ée]e|impasse|place|quai|appartement|b[âa]timent|[ée]tage|"
                         r"cedex)\b|#\s?\d|\b\d{5}\b")
RX_DIR_EXTRANJERA = re.compile(
    r"\b\d{1,5}(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|av\.|boulevard|bd|chemin|all[ée]e|impasse|place|quai)\s+[^.;\n]{2,80}"
    r"|\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Lane|Ln\.?|"
    r"Drive|Court|Ct\.?|Way)\b[^.;\n]{0,60}")
RX_DIR_SUELTA = re.compile(r"(?i)\b\d{2,4}\s*(?:metros|mts\.?|m)\s+(?:al\s+)?(?:norte|sur|este|oeste|noreste|noroeste|"
                           r"sureste|suroeste)\b[^.;\n]{0,140}")

_MAY = "A-ZÁÉÍÓÚÑÜÀÂÄÇÈÊËÎÏÔÖÙÛŸ"
_MIN = "a-záéíóúñüàâäçèêëîïôöùûÿ"
_TOK = rf"(?:[{_MAY}]['’])?[{_MAY}][{_MIN}]+(?:-[{_MAY}][{_MIN}]+)?"
_TOK_M = rf"[{_MAY}]{{2,}}(?:-[{_MAY}]{{2,}})?"
_PART = r"(?:de(?:\s+la|\s+los|\s+las)?|del|du|des|van|von|da|di)"
_SP = r"[ \t\u00a0]+"
RX_SEQ = re.compile(rf"(?<![\w.]){_TOK}(?:{_SP}(?:{_PART}{_SP})?{_TOK}){{0,5}}(?!\w)")
RX_SEQ_M = re.compile(rf"(?<!\w){_TOK_M}(?:{_SP}(?:(?:DE|DEL|DU|DES|VAN|VON)(?:{_SP}(?:LA|LOS|LAS))?{_SP})?{_TOK_M}){{1,5}}(?!\w)")
RX_ANTES = re.compile(rf"(?i)(?<![\w.])(?:{TRATAMIENTOS}|{ROLES})\s*[,:]?\s*(?:(?:el|la)\s+)?(?:se[ñn]or(?:a)?\s+)?$")
RX_DESPUES = re.compile(r"(?i)^\s*,?\s*(?:mayor(?:\s+de\s+edad)?|portador|c[ée]dula|con\s+c[ée]dula|de\s+calidades|"
                        r"casad|solter|divorc|viud|vecin|quien\s+(?:es|fue|se)|born|residing|n[ée]e?\s|demeurant|"
                        r"domicili|of\s+legal\s+age|majeur)")


def _luhn(numero: str) -> bool:
    d = [int(c) for c in solo_digitos(numero)][::-1]
    return len(d) >= 13 and sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d)) % 10 == 0


def detectar_datos(texto: str, reg: Registro) -> None:
    """Datos con forma reconocible: cédulas, teléfonos, correos, cuentas, fincas, placas, direcciones."""
    ocupado: list[tuple[int, int]] = []

    def libre(s, e):
        return all(e <= a or s >= b for a, b in ocupado)

    def tomar(tipo, s, e):
        if libre(s, e) and reg.agregar(tipo, texto[s:e]):
            ocupado.append((s, e))

    for tipo, rx in PATRONES:
        for m in rx.finditer(texto):
            s, e = (m.span("v") if "v" in rx.groupindex else m.span())
            if tipo == "TARJETA" and not _luhn(m.group(0)):
                continue
            if tipo == "TELEFONO" and re.search(r"(?:₡|\$|¢|colones|d[óo]lares|monto|suma)\W*$", texto[max(0, s - 12):s], re.I):
                continue
            tomar(tipo, s, e)
    for tipo, contexto, rx in CONTEXTUALES:
        for m in rx.finditer(texto):
            if re.search(contexto, texto[max(0, m.start() - 70):m.start()], re.I):
                tomar(tipo, *m.span())
    for m in RX_CED_LETRAS.finditer(texto):
        palabras = [w for w in re.split(r"[\s-]+", normalizar(m.group("v"))) if w]
        validas = []
        for w in palabras:
            if w in _NUM_PALABRAS or w.startswith(("veinti", "dieci")):
                validas.append(w)
            else:
                break
        if len(validas) >= 4:
            s = m.start("v")
            fin = s
            for w in validas:
                hallado = re.search(_patron_flexible(w, False), texto[fin:fin + 40], re.I)
                if hallado is None:
                    break
                fin += hallado.end()
            tomar("CEDULA", s, fin)
    for m in DISPARADOR_DIR.finditer(texto):
        resto = texto[m.end():m.end() + 220]
        corte = FIN_DIR.search(resto)
        frag = resto[:corte.start()] if corte else resto[:160]
        frag = frag.rstrip(" ,")
        if DETALLE_DIR.search(frag) and len(frag) >= 8:
            tomar("DIRECCION", m.end(), m.end() + len(frag))
    for rx in (RX_DIR_SUELTA, RX_DIR_EXTRANJERA):
        for m in rx.finditer(texto):
            tomar("DIRECCION", *m.span())


_TRAS_PARTICULA = {"dios", "carmen", "jesus", "cruz", "rosario", "pilar", "angeles", "mar", "lourdes", "fatima",
                   "luz", "paz", "socorro", "mercedes", "asuncion", "concepcion", "dolores"}


def _cortar_particula(tramo: list[str]) -> list[str]:
    """«Marco de Gestión de Riesgos» no es un nombre: tras «de», «del» o «de la» debe venir un nombre o apellido."""
    for i, palabra in enumerate(tramo):
        if normalizar(palabra) not in PARTICULAS or i == 0:
            continue
        j = i
        while j < len(tramo) and normalizar(tramo[j]) in PARTICULAS:
            j += 1
        if j < len(tramo):
            siguiente = normalizar(tramo[j])
            if siguiente not in NOMBRES_PILA and siguiente not in APELLIDOS and siguiente not in _TRAS_PARTICULA:
                return tramo[:i]
    return tramo


def _evaluar_nombre(palabras: list[str], antes: str, despues: str, forzado: bool) -> list[str] | None:
    norm = [normalizar(p) for p in palabras]
    # cortar en palabras que nunca son nombre y quedarse con el tramo más prometedor; cada tramo guarda lo que
    # tenía antes («Testigo Wendolyn Barquero»: «Testigo» queda fuera del nombre, pero cuenta como contexto)
    tramos, actual, previas = [], [], []
    for i, (p, n) in enumerate(zip(palabras, norm)):
        if n in NO_NOMBRE and n not in PARTICULAS:
            if actual:
                tramos.append((actual, previas))
            actual, previas = [], palabras[:i + 1]
        else:
            actual.append(p)
    if actual:
        tramos.append((actual, previas))
    for tramo, previas in tramos:
        antes_tramo = (antes + " " + " ".join(previas)).rstrip()
        con_tratamiento = RX_ANTES.search(antes_tramo) is not None
        tramo = _cortar_particula(tramo)
        while tramo and normalizar(tramo[0]) in PARTICULAS:
            tramo = tramo[1:]
        while tramo and normalizar(tramo[-1]) in PARTICULAS:
            tramo = tramo[:-1]
        claves = [normalizar(t) for t in tramo if normalizar(t) not in PARTICULAS]
        while not con_tratamiento and len(claves) > 1 and claves[0] not in NOMBRES_PILA and claves[0] not in APELLIDOS and (
                any(c in NOMBRES_PILA for c in claves[1:]) or sum(c in APELLIDOS for c in claves[1:]) >= 2):
            tramo, claves = tramo[1:], claves[1:]
            while tramo and normalizar(tramo[0]) in PARTICULAS:
                tramo = tramo[1:]
        if not claves or all(c in LUGARES or c in NO_NOMBRE for c in claves):
            continue
        conocidos = sum(c in NOMBRES_PILA or c in APELLIDOS for c in claves)
        if len(claves) >= 2 and (claves[0] in NOMBRES_PILA or sum(c in APELLIDOS for c in claves) >= 2
                                 or forzado or (conocidos >= 1 and (RX_ANTES.search(antes_tramo) or RX_DESPUES.search(despues)))):
            return tramo
        if len(claves) == 1 and RX_ANTES.search(antes_tramo) and (claves[0] in APELLIDOS or claves[0] in NOMBRES_PILA):
            return tramo
    return None


def detectar_personas(texto: str, reg: Registro, nlp=None) -> None:
    def proponer(s, e, forzado=False):
        frag = texto[s:e]
        palabras = frag.split()
        antes, despues = texto[max(0, s - 45):s], texto[e:e + 40]
        tramo = _evaluar_nombre(palabras, antes, despues, forzado)
        if tramo:
            nombre = " ".join(tramo)
            if frag.isupper():
                nombre = nombre.title().replace(" De ", " de ").replace(" Del ", " del ").replace(" La ", " la ")
            reg.agregar("PERSONA", nombre)

    for m in RX_SEQ.finditer(texto):
        proponer(*m.span())
    for m in RX_SEQ_M.finditer(texto):
        proponer(*m.span())
    if nlp is not None:
        for bloque in re.finditer(r"(?:[^\n]|\n(?!\n))+", texto):
            doc = nlp(bloque.group(0)[:100000])
            for ent in doc.ents:
                if ent.label_ == "PER" and "\n" not in ent.text and len(ent.text.split()) >= 2 and all(
                        w[:1].isupper() or normalizar(w) in PARTICULAS for w in ent.text.split()):
                    inicio = bloque.start() + ent.start_char
                    proponer(inicio, inicio + len(ent.text), forzado=True)


def detectar(texto: str, reg: Registro, nlp=None) -> None:
    from .sensibles import detectar_sensibles
    detectar_datos(texto, reg)
    detectar_sensibles(texto, reg)
    detectar_personas(texto, reg, nlp)


def cargar_nlp():
    """Carga el modelo de spaCy en español si está instalado; sin él, la detección usa solo reglas."""
    try:
        import spacy
    except ImportError:
        log.info("spaCy no está instalado: se detectan nombres solo con reglas.")
        return None
    for modelo in ("es_core_news_lg", "es_core_news_md", "es_core_news_sm"):
        try:
            return spacy.load(modelo, disable=["parser", "lemmatizer", "tagger", "morphologizer", "attribute_ruler"])
        except OSError:
            continue
    log.info("No hay modelo de spaCy en español: se detectan nombres solo con reglas.")
    return None
