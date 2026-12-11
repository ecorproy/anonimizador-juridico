"""RTF y archivos de texto (txt, md, csv, html, xml, json)."""
from __future__ import annotations

import re
from pathlib import Path

from ..detector import Registro, sin_etiquetas
from .base import Analisis, ErrorFormato, Opciones, Resultado

EXT_TEXTO = {".txt", ".md", ".csv", ".tsv", ".html", ".htm", ".xml", ".json", ".eml"}
CODIFICACIONES = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def _leer_texto(ruta: Path) -> tuple[str, str]:
    datos = ruta.read_bytes()
    for cod in CODIFICACIONES:
        try:
            return datos.decode(cod), cod
        except UnicodeDecodeError:
            continue
    raise ErrorFormato("No se reconoce la codificación del archivo de texto.")


def analizar_texto(ruta: Path, op: Opciones) -> Analisis:
    texto, cod = _leer_texto(ruta)
    return Analisis(ruta, texto=texto, datos=cod)


def anonimizar_texto(an: Analisis, reg: Registro, destino: Path, op: Opciones) -> Resultado:
    res = Resultado(an.ruta)
    antes = sum(e.conteo for e in reg.entidades)
    nuevo = reg.reemplazar(an.texto, contar=True)
    res.reemplazos = sum(e.conteo for e in reg.entidades) - antes
    destino.write_text(nuevo, encoding="utf-8-sig" if an.datos == "utf-8-sig" else "utf-8")
    res.salidas.append(destino)
    res.residuos = len(reg.encontrar(sin_etiquetas(nuevo)))
    return res


# ----------------------------------------------------------------- RTF
_RUIDO = r"(?:\\[a-zA-Z]+-?\d* ?|[{}]|\r|\n)*"
RX_INFO = re.compile(r"(\{\\(?:author|operator|company|manager)\s?)([^{}]*)(\})")


def texto_rtf(rtf: str) -> str:
    from striprtf.striprtf import rtf_to_text
    return rtf_to_text(rtf, errors="ignore")


def _caracter_rtf(c: str) -> str:
    """Formas en que un carácter puede aparecer escrito dentro de un RTF."""
    formas = set()
    for variante in {c, c.lower(), c.upper()}:
        formas.add(re.escape(variante))
        if ord(variante) > 127:
            cp = variante.encode("cp1252", errors="ignore")
            if cp:
                formas.add(r"\\'" + cp.hex())
                formas.add(r"\\'" + cp.hex().upper())
            formas.add(r"\\u" + str(ord(variante)) + r" ?(?:\\'[0-9a-fA-F]{2}|\?)?")
    return "(?:" + "|".join(sorted(formas, key=len, reverse=True)) + ")"


def _patron_rtf(variante: str) -> str:
    partes = []
    for c in variante:
        partes.append(r"(?: |\\~)+" if c.isspace() else _caracter_rtf(c))
    return _RUIDO.join(partes)


def analizar_rtf(ruta: Path, op: Opciones) -> Analisis:
    crudo = ruta.read_bytes().decode("latin-1")
    if not crudo.lstrip().startswith("{\\rtf"):
        raise ErrorFormato("El archivo no es un RTF válido.")
    return Analisis(ruta, texto=texto_rtf(crudo), datos=crudo)


def anonimizar_rtf(an: Analisis, reg: Registro, destino: Path, op: Opciones) -> Resultado:
    res = Resultado(an.ruta)
    crudo = RX_INFO.sub(lambda m: m.group(1) + "Anonimizado" + m.group(3), an.datos)
    # Las variantes que aparecen en el texto, de la más larga a la más corta.
    formas = {}
    for s, e, ent in reg.encontrar(an.texto):
        formas.setdefault(an.texto[s:e], ent)
    for forma in sorted(formas, key=len, reverse=True):
        ent = formas[forma]
        etiqueta = "".join(c if ord(c) < 128 else f"\\u{ord(c)}?" for c in ent.etiqueta)
        rx = re.compile(r"(?<![A-Za-z0-9])" + _patron_rtf(forma) + r"(?![A-Za-z0-9])")

        def cambiar(m, _etq=etiqueta, _ent=ent):
            # Se conservan las órdenes de formato y las llaves para no romper el archivo.
            control = "".join(re.findall(r"\\[a-zA-Z]+-?\d* ?|[{}]", re.sub(r"\\'[0-9a-fA-F]{2}|\\u-?\d+ ?\??", "", m.group(0))))
            _ent.conteo += 1
            res.reemplazos += 1
            return _etq + control

        crudo = rx.sub(cambiar, crudo)
    destino.write_bytes(crudo.encode("latin-1"))
    res.salidas.append(destino)
    restante = texto_rtf(crudo)
    res.residuos = len(reg.encontrar(sin_etiquetas(restante)))
    if res.residuos:
        respaldo = destino.with_suffix(".txt")
        respaldo.write_text(reg.reemplazar(restante), encoding="utf-8")
        res.salidas.append(respaldo)
        res.avisos.append(f"El RTF tiene {res.residuos} dato(s) partidos por el formato que no se pudieron "
                          f"reemplazar dentro del RTF. Use la versión en texto: {respaldo.name}")
    return res

