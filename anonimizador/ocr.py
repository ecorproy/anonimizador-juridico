"""Reconocimiento óptico de caracteres con Tesseract, siempre local."""
from __future__ import annotations

import logging
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 600_000_000  # planos y escaneos muy grandes son legítimos aquí

log = logging.getLogger(__name__)

IDIOMA = "spa"                      # obligatorio
IDIOMAS_EXTRA = ("eng", "fra")      # se suman si están: documentos en inglés y francés
_estado = {"listo": False, "cmd": None, "config": "", "idiomas": IDIOMA}
# Cada página se lee en un proceso propio y en paralelo; un hilo por proceso rinde más que varios hilos en uno.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")


def trabajadores() -> int:
    return max(1, min(4, (os.cpu_count() or 2) - 1))


def carpetas_app() -> list[Path]:
    """Carpeta del programa (y, en el .exe, también la carpeta interna de PyInstaller)."""
    if getattr(sys, "frozen", False):
        return [Path(sys.executable).parent, Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))]
    app = Path(__file__).resolve().parent.parent
    return [app, app.parent]  # en la versión portátil, tesseract/ y tessdata/ están junto a app/


def configurar() -> str | None:
    """Ubica tesseract.exe y la carpeta tessdata propia. Devuelve la ruta o None si no está."""
    if _estado["listo"]:
        return _estado["cmd"]
    import pytesseract
    bases = carpetas_app()
    candidatos = [b / "tesseract" / "tesseract.exe" for b in bases] + [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Tesseract-OCR" / "tesseract.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    ]
    cmd = next((str(c) for c in candidatos if c.is_file()), None) or shutil.which("tesseract")
    propias = [b / "tessdata" for b in bases if (b / "tessdata" / f"{IDIOMA}.traineddata").is_file()]
    # La carpeta de idiomas va por variable de entorno y no como --tessdata-dir: en Windows, pytesseract
    # deja las comillas pegadas a la ruta y Tesseract no la encuentra (falla con rutas como C:\Users\...).
    if propias:
        os.environ["TESSDATA_PREFIX"] = str(propias[0])
    config = ""
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    _estado.update(listo=True, cmd=cmd, config=config)
    return cmd


def disponible() -> bool:
    if not configurar():
        return False
    import pytesseract
    try:
        instalados = set(pytesseract.get_languages(config=_estado["config"]))
    except (pytesseract.TesseractError, OSError) as exc:
        log.warning("Tesseract no responde: %s", exc)
        return False
    if IDIOMA not in instalados:
        return False
    _estado["idiomas"] = "+".join([IDIOMA] + [i for i in IDIOMAS_EXTRA if i in instalados])
    try:  # prueba real: que los idiomas carguen de verdad, no solo que aparezcan en la lista
        pytesseract.image_to_string(Image.new("L", (120, 40), 255), lang=_estado["idiomas"], config=_estado["config"])
    except (pytesseract.TesseractError, OSError) as exc:
        log.error("El OCR no pudo cargar los idiomas %s: %s", _estado["idiomas"], exc)
        return False
    return True


def idiomas() -> str:
    return _estado["idiomas"]


@dataclass
class Palabra:
    x0: float
    y0: float
    x1: float
    y1: float
    texto: str
    linea: tuple
    conf: float = 0.0

    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)


def preparar(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return img


def angulo_orientacion(img: Image.Image) -> int:
    """Grados que hay que girar la imagen para que el texto quede derecho (0 si no se puede saber)."""
    import pytesseract
    try:
        osd = pytesseract.image_to_osd(img, config=_estado["config"] + " --psm 0",
                                       output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError as exc:
        log.info("Sin detección de orientación (%s); se deja la página como está.", str(exc)[:80])
        return 0
    if float(osd.get("orientation_conf", 0)) < 2.0:
        return 0  # sin seguridad suficiente: mejor no girar
    return int(osd.get("rotate", 0)) % 360


def calidad(palabras: list[Palabra]) -> float:
    """Confianza media del OCR en palabras de tres letras o más: sirve para elegir la lectura más sana."""
    utiles = [p.conf for p in palabras if len(p.texto) >= 3]
    return sum(utiles) / len(utiles) if utiles else 0.0


def palabras(img: Image.Image, prefijo: str = "o") -> list[Palabra]:
    """Palabras con su caja, en píxeles de `img`."""
    import pytesseract
    escala = 1.0
    trabajo = img.convert("L")
    if trabajo.width < 1600:
        escala = 2.0
        trabajo = trabajo.resize((trabajo.width * 2, trabajo.height * 2), Image.LANCZOS)
    datos = pytesseract.image_to_data(trabajo, lang=_estado["idiomas"], config=_estado["config"] + " --psm 3",
                                      output_type=pytesseract.Output.DICT)
    salida = []
    for i, texto in enumerate(datos["text"]):
        texto = (texto or "").strip()
        if not texto or float(datos["conf"][i]) < 0:
            continue
        x, y, w, h = (datos[k][i] / escala for k in ("left", "top", "width", "height"))
        linea = (prefijo, datos["block_num"][i], datos["par_num"][i], datos["line_num"][i])
        salida.append(Palabra(x, y, x + w, y + h, texto, linea, float(datos["conf"][i])))
    return salida
