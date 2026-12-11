"""Formatos antiguos (.doc, .xls, .ppt) y de LibreOffice (.odt, .ods, .odp): se convierten primero a
.docx, .xlsx o .pptx con el programa de oficina que ya tenga la computadora (Microsoft Office o LibreOffice).
Si no hay ninguno, se explica cómo hacerlo a mano. El archivo original no se toca.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .formatos.base import ErrorFormato

log = logging.getLogger(__name__)

DESTINO = {".doc": ".docx", ".dot": ".docx", ".odt": ".docx", ".wpd": ".docx",
           ".xls": ".xlsx", ".ods": ".xlsx",
           ".ppt": ".pptx", ".pps": ".pptx", ".odp": ".pptx"}
# Códigos de «Guardar como» de Office: Word 16 = docx, Excel 51 = xlsx, PowerPoint 24 = pptx
_OFFICE = {".docx": ("Word.Application", "Documents.Open($o, $false, $true)", "SaveAs2($d, 16)", "Close($false)"),
           ".xlsx": ("Excel.Application", "Workbooks.Open($o, 0, $true)", "SaveAs($d, 51)", "Close($false)"),
           ".pptx": ("PowerPoint.Application", "Presentations.Open($o, $true, $false, $false)", "SaveAs($d, 24)", "Close()")}


def convertible(ruta: Path) -> bool:
    return ruta.suffix.lower() in DESTINO


def _con_office(origen: Path, destino: Path) -> bool:
    app, abrir, guardar, cerrar = _OFFICE[destino.suffix]
    guion = (f"$ErrorActionPreference='Stop'; $o='{origen}'; $d='{destino}'; $a=New-Object -ComObject {app}; "
             f"try {{ $a.DisplayAlerts=0 }} catch {{}}; $x=$a.{abrir}; $x.{guardar}; $x.{cerrar}; $a.Quit()")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", guion], capture_output=True,
                       text=True, timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        log.info("Office no convirtió %s: %s", origen.name, r.stderr[-300:])
    return destino.is_file()


def _soffice() -> str | None:
    candidatos = [shutil.which("soffice"), shutil.which("libreoffice")]
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        raiz = os.environ.get(var)
        if raiz:
            candidatos.append(str(Path(raiz) / "LibreOffice" / "program" / "soffice.exe"))
    return next((c for c in candidatos if c and Path(c).is_file()), None)


def _con_libreoffice(origen: Path, destino: Path) -> bool:
    exe = _soffice()
    if not exe:
        return False
    filtro = {".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx"}[destino.suffix]
    perfil = Path(tempfile.mkdtemp(prefix="lo_perfil_"))
    try:
        r = subprocess.run([exe, f"-env:UserInstallation={perfil.as_uri()}", "--headless", "--convert-to", filtro,
                            "--outdir", str(destino.parent), str(origen)], capture_output=True, text=True, timeout=300,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            log.info("LibreOffice no convirtió %s: %s", origen.name, r.stderr[-300:])
    finally:
        shutil.rmtree(perfil, ignore_errors=True)
    convertido = destino.parent / (origen.stem + destino.suffix)
    if convertido.is_file() and convertido != destino:
        convertido.replace(destino)
    return destino.is_file()


def convertir(origen: Path, carpeta: Path) -> tuple[Path, str]:
    """Devuelve la copia convertida y con qué programa se convirtió."""
    seguro = re.sub(r"[^A-Za-z0-9_-]+", "_", origen.stem).strip("_") or "documento"  # sin comillas ni acentos para Office
    destino = carpeta / (seguro + DESTINO[origen.suffix.lower()])
    copia = carpeta / ("original" + origen.suffix.lower())  # nombre corto y sin acentos: Office es delicado
    shutil.copy2(origen, copia)
    if sys.platform == "win32" and _con_office(copia, destino):
        return destino, "Microsoft Office"
    if _con_libreoffice(copia, destino):
        return destino, "LibreOffice"
    raise ErrorFormato(f"Para leer {origen.suffix} hace falta Microsoft Office o LibreOffice en esta computadora. "
                       f"También puede abrirlo y guardarlo como {DESTINO[origen.suffix.lower()]}.")
