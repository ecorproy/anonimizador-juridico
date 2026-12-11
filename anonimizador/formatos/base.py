"""Piezas comunes a todos los formatos."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


class ErrorFormato(Exception):
    """El archivo no se puede procesar; el mensaje se muestra tal cual a la persona usuaria."""


@dataclass
class Opciones:
    dpi: int = 300
    pdf_de_imagenes: bool = True
    word_editable: bool = False  # PDF escaneados e imágenes: entregar también un .docx con el texto anonimizado
    ocr_disponible: bool = True
    progreso: Callable[..., None] = lambda _m, _f=None: None  # (mensaje, fracción de 0 a 1 o None)
    cancelado: Callable[[], bool] = lambda: False


@dataclass
class Analisis:
    ruta: Path
    texto: str = ""
    datos: Any = None
    avisos: list[str] = field(default_factory=list)


@dataclass
class Resultado:
    origen: Path
    salidas: list[Path] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    residuos: int = 0
    paginas: int = 0
    paginas_con_texto: int = 0
    paginas_en_blanco: int = 0
    reemplazos: int = 0
    rostros: int = 0
    firmas: int = 0
    huellas: dict = field(default_factory=dict)  # nombre de archivo -> SHA-256

    @property
    def cobertura_ocr(self) -> float | None:
        con_contenido = self.paginas - self.paginas_en_blanco
        if not self.paginas:
            return None
        return 100.0 if con_contenido == 0 else 100.0 * self.paginas_con_texto / con_contenido


class Cancelado(ErrorFormato):
    """La persona pidió detener el trabajo: corta el lote entero, no solo el archivo en curso."""


def comprobar_cancelado(op: Opciones) -> None:
    if op.cancelado():
        raise Cancelado("Se detuvo el trabajo a pedido de la persona usuaria.")
