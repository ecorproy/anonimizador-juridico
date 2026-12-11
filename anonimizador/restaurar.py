"""Ida y vuelta con una IA externa: se le entrega el texto anonimizado y, cuando responde, se vuelven a poner
los nombres y datos reales en su respuesta. La clave queda en esta computadora; la IA nunca la ve.

La IA a veces reescribe las etiquetas («PERSONA 1», «Persona 1», «[Persona 1]»): se aceptan esas variantes.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from pathlib import Path

from .detector import Registro


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def tabla_de_registro(reg: Registro) -> dict[str, str]:
    return {e.etiqueta: e.valor for e in reg.entidades if e.etiqueta}


def tabla_de_csv(datos: bytes) -> dict[str, str]:
    """Lee la CLAVE_REVERSIBLE_….csv que deja el programa (separada por punto y coma)."""
    texto = datos.decode("utf-8-sig", errors="replace")
    filas = csv.reader(io.StringIO(texto), delimiter=";")
    cabecera = next(filas, [])
    if len(cabecera) < 3 or "etiqueta" not in _sin_tildes(cabecera[0]).lower():
        raise ValueError("El archivo no parece una clave del Anonimizador (CLAVE_REVERSIBLE_….csv).")
    return {f[0]: f[2] for f in filas if len(f) >= 3 and f[0]}


def _patron(etiqueta: str) -> str:
    nucleo = etiqueta.strip("[]").strip()
    partes = [re.escape(p) for p in _sin_tildes(nucleo).split()]
    flexible = r"\s+".join(partes)
    final = r"(?!\d)" if nucleo[-1:].isdigit() else r"(?![A-Za-z])"
    if etiqueta.startswith("["):
        return r"(?:\[\s*)?(?<![\w])" + flexible + final + r"(?:\s*\])?"
    return r"(?<![\w.])" + flexible + final


def restaurar_texto(texto: str, tabla: dict[str, str]) -> tuple[str, int]:
    """Devuelve el texto con los datos reales y cuántos reemplazos hizo."""
    if not tabla:
        return texto, 0
    orden = sorted(tabla, key=len, reverse=True)
    rx = re.compile("|".join(f"(?P<e{i}>{_patron(e)})" for i, e in enumerate(orden)), re.I)
    base = _sin_tildes(texto)  # mismas posiciones: quitar tildes no cambia la cantidad de letras en estos textos
    if len(base) != len(texto):
        base = texto
    partes, pos, cuenta = [], 0, 0
    for m in rx.finditer(base):
        indice = int(m.lastgroup[1:])
        partes.append(texto[pos:m.start()])
        partes.append(tabla[orden[indice]])
        pos = m.end()
        cuenta += 1
    partes.append(texto[pos:])
    return "".join(partes), cuenta


def restaurar_archivo(origen: Path, destino: Path, tabla: dict[str, str]) -> int:
    """Restaura una respuesta guardada como .txt, .md o .docx."""
    ext = origen.suffix.lower()
    if ext in (".txt", ".md", ".csv"):
        texto, n = restaurar_texto(origen.read_text(encoding="utf-8-sig", errors="replace"), tabla)
        destino.write_text(texto, encoding="utf-8")
        return n
    if ext == ".docx":
        import docx
        documento = docx.Document(str(origen))
        total = 0
        parrafos = list(documento.paragraphs)
        for tabla_doc in documento.tables:
            for fila in tabla_doc.rows:
                for celda in fila.cells:
                    parrafos.extend(celda.paragraphs)
        for p in parrafos:
            nuevo, n = restaurar_texto(p.text, tabla)
            if n:
                for r in p.runs[1:]:
                    r.text = ""
                if p.runs:
                    p.runs[0].text = nuevo
                total += n
        documento.save(str(destino))
        return total
    raise ValueError("Para restaurar, use un archivo .txt, .md o .docx, o pegue el texto.")
