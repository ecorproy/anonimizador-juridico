"""Lectura y escritura de PDF con componentes de licencia abierta sin versión comercial
(PDFium mediante pypdfium2, BSD/Apache; ReportLab, BSD). Así el programa puede firmarse gratis con
SignPath Foundation, que no acepta componentes con licencia doble comercial.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PIL import Image

from .formatos.base import ErrorFormato
from .ocr import Palabra


MAX_PIXELES = 7000  # lado mayor de la imagen de una página


class PaginaPDF:
    def __init__(self, pagina):
        self._p = pagina
        self.ancho, self.alto = pagina.get_size()
        self.rotacion = pagina.get_rotation()

    def palabras(self, escala: float) -> list[Palabra]:
        """Palabras del texto digital con su caja, en píxeles de una imagen a `escala` (ppp / 72)."""
        tp = self._p.get_textpage()
        try:
            total = tp.count_chars()
            texto = tp.get_text_range(0, total) if total else ""
            salida, actual, linea = [], [], 0

            def cerrar():
                if actual:
                    cajas = [c for _ch, c in actual if c[2] > c[0] or c[3] > c[1]]
                    if cajas:
                        l, b = min(c[0] for c in cajas), min(c[1] for c in cajas)
                        r, t = max(c[2] for c in cajas), max(c[3] for c in cajas)
                        salida.append(Palabra(l * escala, (self.alto - t) * escala, r * escala, (self.alto - b) * escala,
                                              "".join(ch for ch, _c in actual), ("n", 0, linea)))
                    actual.clear()

            for i, ch in enumerate(texto[:total]):
                if ch in "\r\n":
                    cerrar()
                    if ch == "\n":
                        linea += 1
                elif ch.isspace():
                    cerrar()
                else:
                    actual.append((ch, tp.get_charbox(i)))
            cerrar()
            return salida
        finally:
            tp.close()

    def imagenes(self, escala: float) -> list[tuple[float, float, float, float]]:
        import pypdfium2.raw as c
        cajas = []
        for obj in self._p.get_objects(filter=[c.FPDF_PAGEOBJ_IMAGE], max_depth=5):
            l, b, r, t = obj.get_bounds()
            cajas.append((l * escala, (self.alto - t) * escala, r * escala, (self.alto - b) * escala))
        return cajas

    def area_imagenes(self) -> float:
        total = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in self.imagenes(1.0))
        return total / max(1.0, self.ancho * self.alto)

    def cerrar(self):
        self._p.close()

    def dpi(self, pedido: int) -> float:
        """Resolución para esta página: la pedida, salvo en láminas enormes (planos A0), donde se limita."""
        return min(float(pedido), MAX_PIXELES * 72 / max(1.0, self.ancho, self.alto))

    def render(self, dpi: float) -> Image.Image:
        mapa = self._p.render(scale=dpi / 72)
        try:
            return mapa.to_pil().convert("RGB")  # convert() hace una copia: el mapa se puede cerrar
        finally:
            mapa.close()

    def texto(self) -> str:
        tp = self._p.get_textpage()
        try:
            return tp.get_text_range()
        finally:
            tp.close()


REABRIR_CADA = 8  # PDFium guarda en memoria las imágenes ya decodificadas hasta cerrar el documento


class DocumentoPDF:
    def __init__(self, ruta: Path):
        import pypdfium2 as pdfium
        self.ruta = ruta
        try:
            self._d = pdfium.PdfDocument(str(ruta))
        except pdfium.PdfiumError as exc:
            if "password" in str(exc).lower():
                raise ErrorFormato("El PDF está protegido con contraseña. Ábralo, quite la protección y vuelva a "
                                   "intentarlo.") from exc
            raise ErrorFormato(f"El PDF está dañado o no es un PDF válido ({exc}).") from exc

    def __len__(self) -> int:
        return len(self._d)

    def __iter__(self):
        # cada página se cierra al terminar con ella: PDFium guarda sus imágenes decodificadas mientras esté abierta
        import pypdfium2 as pdfium
        for i in range(len(self._d)):
            if i and i % REABRIR_CADA == 0:  # así un PDF de cientos de páginas no llena la memoria
                self._d.close()
                self._d = pdfium.PdfDocument(str(self.ruta))
            pagina = PaginaPDF(self._d[i])
            try:
                yield pagina
            finally:
                pagina.cerrar()

    def pagina(self, n: int) -> PaginaPDF:
        return PaginaPDF(self._d[n])

    def close(self):
        self._d.close()

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.close()


class EscritorPDF:
    """PDF de salida: cada página es la imagen tachada más una capa de texto invisible."""

    def __init__(self, destino: Path):
        from reportlab import rl_config
        from reportlab.pdfgen.canvas import Canvas
        rl_config.useA85 = 0  # imágenes en binario: un 25 % menos de tamaño
        self.destino = destino
        self.c = Canvas(str(destino), pageCompression=1)
        self.c.setCreator("Anonimizador Jurídico")
        self.c.setProducer("Anonimizador Jurídico")
        self.c.setAuthor("")
        self.c.setTitle("")
        self.c.setSubject("")
        self.temporal = Path(tempfile.mkdtemp(prefix="anonimizador_pdf_"))
        self.paginas = 0

    def agregar(self, img: Image.Image, trazos, escala: float, jpeg: bytes):
        from reportlab.pdfbase.pdfmetrics import stringWidth
        ancho, alto = img.width / escala, img.height / escala
        c = self.c
        c.setPageSize((ancho, alto))
        # por archivo y no en memoria: ReportLab guardaría la imagen decodificada de cada página hasta el final
        self.paginas += 1
        archivo = self.temporal / f"p{self.paginas}.jpg"
        archivo.write_bytes(jpeg)
        c.drawImage(str(archivo), 0, 0, ancho, alto)
        for t in trazos:
            texto = (t.texto or "").strip()
            if not texto:
                continue
            texto = texto.encode("cp1252", "replace").decode("cp1252") + " "
            x0, y0, x1, y1 = (v / escala for v in t.caja)
            h = max(2.0, y1 - y0)
            tam = h * 0.85
            largo = stringWidth(texto.rstrip(), "Helvetica", tam)
            if largo <= 0:
                continue
            objeto = c.beginText()
            objeto.setTextRenderMode(3)  # invisible: solo para buscar y copiar
            objeto.setFont("Helvetica", tam)
            objeto.setHorizScale(max(20.0, min(500.0, 100.0 * (x1 - x0) / largo)))
            objeto.setTextOrigin(x0, alto - y1 + h * 0.18)
            objeto.textOut(texto)
            c.drawText(objeto)
        c.showPage()

    def cerrar(self):
        try:
            self.c.save()
        finally:
            shutil.rmtree(self.temporal, ignore_errors=True)


def textos_por_pagina(ruta: Path) -> list[str]:
    with DocumentoPDF(ruta) as doc:
        return [p.texto() for p in doc]
