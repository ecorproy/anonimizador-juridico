"""Búsqueda profunda: amplía la detección y ordena el resultado en la guía ABC.

La búsqueda normal solo marca lo que reconoce con seguridad. La profunda agrega candidatos menos seguros
(nombres que no están en las listas, números que pueden ser identificaciones, edades, cuentas de redes
sociales, placas sin la palabra «placa») y los marca como «posibles» para que la persona decida.
Se corre sobre el texto ya leído: no repite el OCR.

La guía sigue los límites del ensayo «¿Podemos o debemos?»: datos personales y sensibles (Ley N.° 8968),
personas menores de edad (Código de la Niñez y la Adolescencia) y violencia doméstica (Ley N.° 7586).
"""
from __future__ import annotations

import re

from .detector import RX_ANTES, Registro, normalizar
from .nombres import APELLIDOS, LUGARES, NO_NOMBRE, NOMBRES_PILA

_MAY = "A-ZÁÉÍÓÚÑÜÀÂÄÇÈÊËÎÏÔÖÙÛŸ"
_MIN = "a-záéíóúñüàâäçèêëîïôöùûÿ"
RX_SECUENCIA = re.compile(rf"(?<![\w.])[{_MAY}][{_MIN}]+(?:[ \t]+(?:(?:de|del|de la|de los)[ \t]+)?[{_MAY}][{_MIN}]+){{1,4}}(?!\w)")
RX_MAYUSCULAS = re.compile(rf"(?<!\w)[{_MAY}]{{3,}}(?:[ \t]+[{_MAY}]{{2,}}){{1,4}}(?!\w)")
# terminaciones de sustantivos y adjetivos («Gestión», «Estratégico», «Municipal») que no suelen ser apellidos
NO_APELLIDO = re.compile(r"(?:cion|sion|dad|tad|miento|ismo|ico|ica|icos|icas|ivo|iva|ivos|ivas|al|ales|ario|aria|orio|"
                         r"oria|encia|ancia|ente|entes|ante|ura|eza|ista|ble|bles|ion|ones|ores|aje|tud)$")
# sustantivos que aparecen con mayúscula en oficios y resoluciones y no forman parte de un nombre
COMUNES = set("""trabajo sede materia junta juntas educacion recursos fondos asunto consulta proceso subproceso
macroproceso gestor gestora director directora supervisor supervisora regional centro centros oficina area unidad
servicio servicios plataforma proveeduria tesoreria contabilidad presupuesto humanos talento capitulo anexo atentamente
heredia cartago alajuela puntarenas guanacaste limon escazu asuntos juridicos juridica estrategico planificacion
control interno auditoria gerencia jefatura coordinacion comision comisiones hacienda obras publicas transito policia
tecnologia estados unidos organo asesor alto nivel carta persona personas adulta adulto mayor nueva nuevo parlamento
europeo europea union naciones unidas compartir esto inicio entrada archivos categorias principal general
future generations white house office technology policy making automated systems work park new york national
institute standards framework profile management risk bill rights report final global digital compact pact
""".split())
# encabezados de columna o de campo que pueden quedar debajo de un nombre en una tabla
CAMPOS = {"cedula", "telefono", "correo", "nombre", "direccion", "fecha", "firma", "monto", "edad", "cargo",
          "puesto", "domicilio", "email", "phone", "name", "address", "date", "signature", "nom", "adresse"}
RX_NUMERO = re.compile(r"(?<![\w/.,-])(?:\d{6,12}|\d{1,4}(?:-\d{3,6}){1,3})(?![\w/-]|[.,]\d)")
NO_IDENTIFICADOR = re.compile(r"(?i)(?:ley|n\.?\s?[°º]|no\.|n[úu]mero\s+de\s+(?:voto|sentencia|resoluci[óo]n|oficio|acuerdo)|"
                              r"voto|sentencia|resoluci[óo]n|oficio|art[íi]culo|art\.|decreto|expediente|exp\.|sesi[óo]n|"
                              r"acuerdo|dictamen|circular|gaceta|alcance|tomo|folio|p[áa]gina|p\.|inciso|₡|\$|¢|colones|"
                              r"d[óo]lares|monto|suma|total|año|hora)\W*(?:\w+\W+){0,2}$")
RX_EDAD = re.compile(r"(?i)(?<![\w-])(?P<v>(?:\d{1,3}|[a-záéíóú]+(?:\s+y\s+[a-záéíóú]+)?)\s+años\s+de\s+edad)")
RX_RED_SOCIAL = re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:facebook|fb|instagram|twitter|x|tiktok|linkedin)\.com/[\w.\-/]+"
                           r"|(?<![\w@])@[A-Za-z][\w.]{2,29}\b")
RX_PLACA_SUELTA = re.compile(r"(?<![\w-])[A-Z]{3}-\d{3}(?![\w-])")

# ------------------------------------------------------------------ identificación indirecta
# Con el cargo, la dependencia, el cantón, la fecha y el número de oficio se sabe quién firmó o recibió,
# aunque el nombre esté tachado: siguen siendo datos de una persona identificable.
_LUGAR = rf"[{_MAY}][{_MIN}]+(?:[ \t]+(?:de[ \t]+)?[{_MAY}][{_MIN}]+){{0,2}}"
RX_LUGAR = re.compile(rf"(?:Municipalidad|Concejo\s+Municipal|Concejo\s+de\s+Distrito|Comit[ée]\s+Cantonal(?:\s+de\s+Deportes"
                      rf"(?:\s+y\s+Recreaci[óo]n)?)?|Cant[óo]n|cant[óo]n|Provincia|provincia|Distrito|distrito|vecin[oa]s?|"
                      rf"Intendencia)\s+(?:del?\s+)?(?:Cant[óo]n\s+(?:Central\s+)?de\s+)?(?P<v>{_LUGAR})")
_CARGOS = (r"Alcalde(?:sa)?(?:\s+Municipal)?|Vicealcalde(?:sa)?(?:\s+(?:Primer[oa]|Segund[oa]))?|Intendente|"
           r"Presidente(?:a)?\s+(?:Municipal|del\s+Concejo(?:\s+Municipal)?)|Secretari[oa]\s+(?:Municipal|del\s+Concejo(?:\s+Municipal)?)|"
           r"Regidor(?:a)?\s+(?:Propietari[oa]|Suplente)|S[íi]ndic[oa]\s+(?:Propietari[oa]|Suplente)|"
           r"Auditor(?:a)?\s+Intern[oa]|Proveedor(?:a)?\s+(?:Municipal|Institucional)|Tesorer[oa]\s+Municipal")
# Director, jefe, coordinador o gestor se toman solo en el bloque de firma o de destinatario (ver abajo):
# en el cuerpo del texto suelen ser menciones generales («el Director Regional de Educación»).
RX_CARGO = re.compile(rf"(?<![\w])(?:{_CARGOS})(?![\w])|(?<![\w])(?:ALCALDE(?:SA)?(?:\s+MUNICIPAL)?|VICEALCALDE(?:SA)?)(?![\w])")
RX_DEPENDENCIA = re.compile(
    r"(?m)^[ \t]*(?P<v>(?:Macroproceso|Subproceso|Proceso|Departamento|[ÁA]rea|Unidad|Oficina|Direcci[óo]n|Gerencia|"
    r"Secci[óo]n|Despacho|Alcald[íi]a|Contabilidad|Tesorer[íi]a|Proveedur[íi]a|Asesor[íi]a|Auditor[íi]a|"
    r"Secretar[íi]a|Recursos\s+Humanos|Talento\s+Humano|Gesti[óo]n|Coordinaci[óo]n|Plataforma)\b[^\n:]{0,70}?)[ \t]*$")
# dentro del texto: «Gestor 1 del Subproceso de Asuntos Jurídicos»
RX_DEPENDENCIA_TEXTO = re.compile(rf"(?P<v>(?:Macroproceso|Subproceso|Departamento|Unidad|Proceso)\s+(?:de\s+|del\s+)?"
                                  rf"[{_MAY}][{_MIN}]+(?:\s+(?:de\s+|del\s+|y\s+)?[{_MAY}][{_MIN}]+){{0,4}})")
RX_CARGO_NUMERADO = re.compile(r"(?<![\w])(?:Gestor(?:a)?|Profesional|T[ée]cnic[oa]|Asistente|Oficinista|Analista)"
                               r"\s+(?:Municipal\s+)?\d[A-C]?(?![\w])")
_MESES = r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|setiembre|septiembre|octubre|noviembre|diciembre"
RX_FECHA = re.compile(rf"(?i)(?<![\w/])(?:(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)[ ,]+)?"
                      rf"\d{{1,2}}\s+de\s+(?:{_MESES})\s+(?:de(?:l)?\s+)?\d{{4}}|(?<![\w/])\d{{1,2}}/\d{{1,2}}/\d{{2,4}}(?![\w/])")
NO_FECHA = re.compile(r"(?i)(?:voto|sentencia|resoluci[óo]n|ley|decreto|sesi[óo]n|gaceta|dictamen|acta|acuerdo|"
                      r"reglamento|circular|horas|hrs\.?)[^.\n]{0,60}$")
RX_OFICIO = re.compile(r"(?<![\w-])[A-Z]{2,6}(?:-[A-Z]{1,6}){0,3}-\d{2,6}-(?:19|20)\d{2}(?![\w-])")


def _parece_nombre(palabras: list[str]) -> bool:
    claves = [normalizar(p) for p in palabras if normalizar(p) not in {"de", "del", "la", "los"}]
    if len(claves) < 2 or len(claves) > 5:
        return False
    if normalizar(palabras[0]) in {"la", "el", "los", "las", "de", "del"}:
        return False
    if any(c in NO_NOMBRE or c in COMUNES or (c in LUGARES and c not in APELLIDOS) for c in claves):
        return False
    if not all(c in NOMBRES_PILA or c in APELLIDOS or not NO_APELLIDO.search(c) for c in claves):
        return False
    conocidos = sum(c in NOMBRES_PILA or c in APELLIDOS for c in claves)
    # sin ningún nombre o apellido conocido, solo se proponen nombres de dos palabras («Ian Malcolm»)
    return conocidos >= 1 or len(claves) == 2


def busqueda_profunda(texto: str, reg: Registro) -> int:
    """Agrega candidatos menos seguros, marcados como posibles. Devuelve cuántos datos nuevos encontró."""
    antes = len(reg.entidades)

    def proponer(tipo: str, valor: str):
        valor = valor.strip(" ,;:.")
        if not valor or any(valor in e.variantes or valor in e.sueltas for e in reg.entidades):
            return
        ent = reg.agregar(tipo, valor)
        if ent is not None and len(reg.entidades) > antes and ent is reg.entidades[-1]:
            ent.dudoso = True

    for rx in (RX_SECUENCIA, RX_MAYUSCULAS):
        for m in rx.finditer(texto):
            palabras = m.group(0).split()
            if rx is RX_MAYUSCULAS and not any(normalizar(p) in NOMBRES_PILA or normalizar(p) in APELLIDOS for p in palabras):
                continue  # en mayúsculas sostenidas van títulos y rótulos: se exige un nombre o apellido conocido
            if _parece_nombre(palabras):
                nombre = " ".join(palabras)
                if nombre.isupper():
                    nombre = nombre.title()
                proponer("PERSONA", nombre)
    for m in re.finditer(rf"(?P<v>[{_MAY}][{_MIN}]{{2,}})", texto):
        previo = texto[max(0, m.start() - 45):m.start()]
        clave = normalizar(m.group("v"))
        if RX_ANTES.search(previo) and clave not in NO_NOMBRE and not NO_APELLIDO.search(clave):
            proponer("PERSONA", m.group("v"))
    for m in RX_NUMERO.finditer(texto):
        if not NO_IDENTIFICADOR.search(texto[max(0, m.start() - 40):m.start()]) and not re.fullmatch(r"(?:19|20)\d{2}", m.group(0)):
            proponer("IDENTIFICADOR", m.group(0))
    for m in RX_EDAD.finditer(texto):
        proponer("EDAD", m.group("v"))
    for m in RX_RED_SOCIAL.finditer(texto):
        proponer("RED_SOCIAL", m.group(0))
    for m in RX_PLACA_SUELTA.finditer(texto):
        proponer("PLACA", m.group(0))
    indirectos(texto, reg, proponer)
    reg.tachar_imagenes = True
    return len(reg.entidades) - antes


def indirectos(texto: str, reg: Registro, proponer) -> None:
    for m in RX_LUGAR.finditer(texto):
        lugar = m.group("v")
        if normalizar(lugar.split()[0]) not in {"la", "el", "los", "las"}:
            proponer("LUGAR", lugar)
    for m in RX_CARGO.finditer(texto):
        proponer("CARGO", m.group(0))
    for m in RX_DEPENDENCIA.finditer(texto):
        if len(m.group("v").split()) <= 8:
            proponer("DEPENDENCIA", m.group("v"))
    for m in RX_DEPENDENCIA_TEXTO.finditer(texto):
        proponer("DEPENDENCIA", m.group("v"))
    for m in RX_CARGO_NUMERADO.finditer(texto):
        proponer("CARGO", m.group(0))
    for m in RX_FECHA.finditer(texto):
        if not NO_FECHA.search(texto[max(0, m.start() - 70):m.start()]):
            proponer("FECHA", m.group(0))
    for m in RX_OFICIO.finditer(texto):
        proponer("OFICIO", m.group(0))
    # renglones cortos debajo de un nombre (bloque de destinatario o de firma): cargo o dependencia
    lineas = texto.split("\n")
    for i, linea in enumerate(lineas):
        if not any(e.tipo == "PERSONA" and e.activo for _s, _e, e in reg.encontrar(linea)):
            continue
        for sig in lineas[i + 1:i + 4]:
            sig = sig.strip()
            titulo = all(w[:1].isupper() or w.isdigit() or w.lower() in {"de", "del", "la", "las", "los", "y", "e"}
                         for w in sig.split())
            if (not sig or ":" in sig or not 2 <= len(sig.split()) <= 6 or not titulo
                    or normalizar(sig.split()[0]) in CAMPOS
                    or reg.encontrar(sig) or re.match(r"(?i)(?:estimad|se[ñn]or|asunto|ref|presente|s\.\s?m|v\.\s?b)", sig)):
                continue
            proponer("CARGO", sig)


# ------------------------------------------------------------------ guía ABC
GUIA = [
    ("A", "Identidad de las personas", "Ley N.° 8968, art. 3",
     "Nombres, cédulas (también en la firma digital), DIMEX, pasaportes, fechas de nacimiento y números que identifican.",
     {"PERSONA", "CEDULA", "CED_JURIDICA", "DIMEX", "PASAPORTE", "SEGURO_SOCIAL", "FECHA_NAC", "IDENTIFICADOR"}),
    ("B", "Contacto, ubicación y bienes", "Ley N.° 8968, art. 3",
     "Teléfonos, correos, redes sociales, direcciones, fincas, planos, placas y cuentas.",
     {"TELEFONO", "CORREO", "RED_SOCIAL", "DIRECCION", "FINCA", "PLANO", "PLACA", "CUENTA", "TARJETA"}),
    ("C", "Datos sensibles", "Ley N.° 8968, arts. 3, inc. e) y 9",
     "Salud, vida y orientación sexual, origen étnico, religión, opiniones políticas, afiliación sindical y condición socioeconómica.",
     {"SALUD", "SENSIBLE"}),
    ("D", "Personas menores de edad", "Código de la Niñez y la Adolescencia, arts. 25 y 27",
     "Todo dato que permita identificarlas como autoras o víctimas: edad, centro educativo, grado escolar.",
     {"EDAD_MENOR", "EDUCATIVO", "GRADO", "EDAD"}),
    ("E", "Violencia doméstica y casos protegidos", "Ley contra la Violencia Doméstica, art. 4",
     "Números de expediente y datos ligados a medidas de protección, que son confidenciales.",
     {"EXPEDIENTE"}),
    ("F", "Identificación indirecta", "Ley N.° 8968, art. 3, inc. b): persona identificable",
     "Cargo, dependencia, cantón, fechas, número de oficio, membrete y logos: juntos dicen quién firmó o recibió "
     "aunque el nombre esté tachado.",
     {"CARGO", "DEPENDENCIA", "LUGAR", "FECHA", "OFICIO"}),
]
A_OJO = ("G", "Lo que se revisa a ojo", "Supervisión humana efectiva",
         "Firmas manuscritas, sellos, fotografías y rostros, anotaciones a mano y tablas escaneadas mal leídas: "
         "el programa no los reconoce. Abra el resultado y revíselo antes de usarlo.")


def guia(reg: Registro) -> list[dict]:
    salida = []
    for letra, titulo, base, que, tipos in GUIA:
        ents = [e for e in reg.entidades if e.tipo in tipos]
        salida.append({"letra": letra, "titulo": titulo, "base": base, "que": que,
                       "encontrados": len(ents), "tachados": sum(e.activo for e in ents),
                       "posibles": sum(e.dudoso for e in ents)})
    letra, titulo, base, que = A_OJO
    salida.append({"letra": letra, "titulo": titulo, "base": base, "que": que, "encontrados": None,
                   "tachados": None, "posibles": None})
    return salida
