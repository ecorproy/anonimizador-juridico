"""PDF e imágenes: cada página se vuelve imagen tachada con capa de texto completa (OCR o digital).

Pensado también para archivos grandes (cientos de páginas, 400 MB o más): las páginas se leen con OCR
en paralelo, nunca se guardan todas en memoria y el PDF de salida se escribe por tramos.
"""
from __future__ import annotations

import io
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageSequence

from .. import ocr
from ..detector import Registro, sin_etiquetas
from .. import visual
from ..paginas import ModeloPagina, Trazo, calcular_trazos, jpeg, renglones, tachar
from ..pdfbase import DocumentoPDF, EscritorPDF, textos_por_pagina
from .base import Analisis, ErrorFormato, Opciones, Resultado, comprobar_cancelado

log = logging.getLogger(__name__)

EXT_IMAGEN = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp", ".gif"}


def _solapa(p: ocr.Palabra, otras: list[ocr.Palabra]) -> bool:
    for q in otras:
        ix = min(p.x1, q.x1) - max(p.x0, q.x0)
        iy = min(p.y1, q.y1) - max(p.y0, q.y0)
        if ix > 0 and iy > 0 and ix * iy > 0.3 * max(1.0, p.area()):
            return True
    return False


def _leer(img: Image.Image, permitir_giro: bool) -> tuple[list[ocr.Palabra], int]:
    giro = ocr.angulo_orientacion(img) if permitir_giro else 0
    if not giro:
        return ocr.palabras(img), 0
    # La detección de orientación a veces se equivoca (sellos, manchas): se lee de las dos formas y gana la más sana.
    girada = ocr.palabras(img.rotate(-giro, expand=True))
    derecha = ocr.palabras(img)
    if ocr.calidad(derecha) >= ocr.calidad(girada):
        return derecha, 0
    return girada, giro


class _Lector:
    """Lee páginas con OCR en paralelo, con un tope de páginas en vuelo para cuidar la memoria."""

    def __init__(self, total: int, op: Opciones, nombre: str, verbo: str):
        self.total, self.op, self.nombre, self.verbo = total, op, nombre, verbo
        self.modelos: list[ModeloPagina | None] = [None] * total
        self.pendientes: dict = {}
        self.pool = ThreadPoolExecutor(ocr.trabajadores())
        self.listas = 0
        self.avisos: list[str] = []
        self.imagenes: dict[int, list] = {}

    def directo(self, n: int, palabras: list[ocr.Palabra]):
        self.modelos[n] = ModeloPagina(palabras, imagenes=self.imagenes.get(n, [])).armar()
        self._avance()

    def ocr(self, n: int, img: Image.Image, nativas: list[ocr.Palabra], permitir_giro: bool):
        self.pendientes[n] = (self.pool.submit(_leer, img, permitir_giro), nativas)
        while len(self.pendientes) >= 2 * ocr.trabajadores():
            self._recoger(min(self.pendientes))

    def _recoger(self, n: int):
        import pytesseract
        futuro, nativas = self.pendientes.pop(n)
        try:
            leidas, giro = futuro.result()
        except (pytesseract.TesseractError, OSError) as exc:
            log.error("OCR falló en la página %s de %s: %s", n + 1, self.nombre, exc)
            if not nativas:
                raise ErrorFormato(f"No se pudo leer con OCR la página {n + 1}. Revise que la carpeta tessdata "
                                   "esté completa junto a Anonimizador.exe.") from exc
            self.avisos.append(f"Página {n + 1}: no se pudo leer el texto de sus imágenes; se usó solo el texto digital.")
            leidas, giro = [], 0
        if nativas:
            # en una página digital el OCR solo aporta el texto de sus imágenes: se descarta lo que lee de logos y dibujos
            leidas = [p for p in leidas if p.conf >= 60 and any(c.isalnum() for c in p.texto)]
        self.modelos[n] = ModeloPagina(nativas + [p for p in leidas if not _solapa(p, nativas)], giro,
                                       self.imagenes.get(n, [])).armar()
        self._avance()

    def _avance(self):
        self.listas += 1
        self.op.progreso(f"{self.nombre}: {self.verbo} {self.listas} de {self.total}", self.listas / max(1, self.total))

    def terminar(self) -> list[ModeloPagina]:
        try:
            for n in sorted(self.pendientes):
                comprobar_cancelado(self.op)
                self._recoger(n)
        finally:
            self.pool.shutdown(wait=True, cancel_futures=True)
        return self.modelos


def _marcas_visuales(img: Image.Image, modelo: ModeloPagina, reg: Registro, res: Resultado) -> list[Trazo]:
    """Rostros (siempre) y, con la búsqueda profunda, firmas y sellos de las páginas escaneadas."""
    if not visual.disponible():
        return []
    marcas = [Trazo(c, "[ROSTRO]", True) for c in visual.rostros(img)]
    res.rostros += len(marcas)
    escaneada = modelo.palabras and all(p.linea[0] != "n" for p in modelo.palabras)
    if reg.tachar_imagenes and escaneada and len(modelo.palabras) > 30:
        firmas = [Trazo(c, "[FIRMA O SELLO]", True) for c in visual.tinta_suelta(img, modelo.palabras)]
        res.firmas += len(firmas)
        marcas += firmas
    return marcas


def _guardar_word(destino: Path, paginas: list[list[str]]) -> Path:
    """Word editable con el texto ya anonimizado, una página por página del original."""
    import docx
    from docx.enum.text import WD_BREAK
    documento = docx.Document()
    documento.core_properties.author = "Anonimizado"
    for n, lineas in enumerate(paginas):
        for linea in lineas:
            documento.add_paragraph(linea)
        if n < len(paginas) - 1:
            documento.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    ruta = destino.with_suffix(".docx")
    documento.save(ruta)
    return ruta


class _Escritor:
    """PDF de salida (imagen tachada + capa de texto) escrito con ReportLab."""

    def __init__(self, destino: Path):
        self.escritor = EscritorPDF(destino)

    def agregar(self, img: Image.Image, trazos, escala: float):
        self.escritor.agregar(img, trazos, escala, jpeg(img))

    def cerrar(self):
        self.escritor.cerrar()


# ----------------------------------------------------------------- PDF
def analizar_pdf(ruta: Path, op: Opciones) -> Analisis:
    doc = DocumentoPDF(ruta)
    an = Analisis(ruta)
    lector = _Lector(len(doc), op, ruta.name, "página leída")
    try:
        for n, pagina in enumerate(doc):
            comprobar_cancelado(op)
            dpi = pagina.dpi(op.dpi)
            escala = dpi / 72
            nativas = pagina.palabras(escala) if pagina.rotacion == 0 else []
            escaneada = len(nativas) < 5
            area_pagina = max(1.0, pagina.ancho * pagina.alto * escala * escala)
            imagenes = [] if escaneada else [
                c for c in pagina.imagenes(escala) if (c[2] - c[0]) * (c[3] - c[1]) < 0.6 * area_pagina]
            lector.imagenes[n] = imagenes
            if escaneada or pagina.area_imagenes() > 0.05:
                if op.ocr_disponible:
                    lector.ocr(n, pagina.render(dpi), nativas, permitir_giro=escaneada)
                    continue
                if escaneada:
                    raise ErrorFormato("Este PDF tiene páginas escaneadas y no se encontró el OCR del programa.")
                an.avisos.append(f"Página {n + 1}: tiene imágenes y no se pudo leer su texto (falta el OCR).")
            lector.directo(n, nativas)
        an.datos = lector.terminar()
        an.avisos += lector.avisos
    finally:
        lector.pool.shutdown(wait=True, cancel_futures=True)
        doc.close()
    an.texto = "\n\n".join(m.texto for m in an.datos)
    return an


def anonimizar_pdf(an: Analisis, reg: Registro, destino: Path, op: Opciones) -> Resultado:
    res = Resultado(an.ruta, avisos=list(an.avisos))
    escala = op.dpi / 72
    origen = DocumentoPDF(an.ruta)
    escritor = _Escritor(destino)
    total = len(origen)
    textos: list[list[str]] = []
    try:
        for n, (pagina, modelo) in enumerate(zip(origen, an.datos), 1):
            comprobar_cancelado(op)
            op.progreso(f"{an.ruta.name}: anonimizando página {n} de {total}", n / max(1, total))
            dpi = pagina.dpi(op.dpi)
            escala = dpi / 72
            img = pagina.render(dpi)
            if modelo.giro:
                img = img.rotate(-modelo.giro, expand=True)
            trazos = calcular_trazos(modelo, reg, contar=True)
            res.reemplazos += sum(t.tachado and bool(t.texto) for t in trazos)
            if reg.tachar_imagenes and not modelo.giro:
                trazos += [Trazo(caja, "[IMAGEN]", True) for caja in modelo.imagenes]
            trazos += _marcas_visuales(img, modelo, reg, res)
            if op.word_editable:
                textos.append(renglones(trazos))
            escritor.agregar(tachar(img, trazos), trazos, escala)
        escritor.cerrar()
    finally:
        origen.close()
    res.salidas.append(destino)
    if op.word_editable:
        res.salidas.append(_guardar_word(destino, textos))
    verificar_pdf(destino, reg, res, an.datos)
    return res


def verificar_pdf(ruta: Path, reg: Registro, res: Resultado, modelos: list[ModeloPagina]) -> None:
    textos = textos_por_pagina(ruta)
    res.paginas += len(textos)
    for texto, modelo in zip(textos, modelos):
        texto = texto.strip()
        if texto:
            res.paginas_con_texto += 1
            res.residuos += len(reg.encontrar(sin_etiquetas(texto)))
        elif not modelo.palabras:
            res.paginas_en_blanco += 1


# ----------------------------------------------------------------- imágenes
def _abrir_imagen(ruta: Path) -> Image.Image:
    try:
        return Image.open(ruta)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ErrorFormato(f"La imagen no se puede abrir ({exc}).") from exc


def _cuadros(img: Image.Image):
    """Recorre los cuadros (páginas de un TIFF) uno por uno, sin cargarlos todos a la vez."""
    for cuadro in ImageSequence.Iterator(img):
        yield ocr.preparar(cuadro.copy())


def analizar_imagen(ruta: Path, op: Opciones) -> Analisis:
    if not op.ocr_disponible:
        raise ErrorFormato("Para leer imágenes hace falta el OCR del programa, que no se encontró.")
    an = Analisis(ruta)
    img = _abrir_imagen(ruta)
    total = getattr(img, "n_frames", 1)
    lector = _Lector(total, op, ruta.name, "imagen leída")
    try:
        for n, cuadro in enumerate(_cuadros(img)):
            comprobar_cancelado(op)
            lector.ocr(n, cuadro, [], permitir_giro=True)
        an.datos = lector.terminar()
    finally:
        lector.pool.shutdown(wait=True, cancel_futures=True)
    an.texto = "\n\n".join(m.texto for m in an.datos)
    return an


def tachar_imagen_suelta(datos: bytes, reg: Registro, formato: str) -> tuple[bytes, int]:
    """Para imágenes incrustadas en Word o PowerPoint. Devuelve los bytes nuevos y los reemplazos hechos."""
    img = ocr.preparar(Image.open(io.BytesIO(datos)))
    modelo = ModeloPagina(ocr.palabras(img)).armar()
    trazos = calcular_trazos(modelo, reg, contar=True)
    cambios = sum(t.tachado for t in trazos)
    if not cambios:
        return datos, 0
    buf = io.BytesIO()
    salida = tachar(img, trazos)
    if formato.upper() in ("JPG", "JPEG"):
        salida.convert("RGB").save(buf, "JPEG", quality=92)
    else:
        salida.save(buf, "PNG")
    return buf.getvalue(), cambios


def imagen_tapada(datos: bytes, formato: str) -> bytes:
    """Reemplaza un logo, sello o foto incrustada por un recuadro gris del mismo tamaño que dice [IMAGEN]."""
    original = Image.open(io.BytesIO(datos))
    tapa = Image.new("RGB", original.size, (232, 232, 232))
    alto = min(original.height, max(10, original.width // 6))
    tapa = tachar(tapa, [Trazo((0, (original.height - alto) / 2, original.width, (original.height + alto) / 2),
                               "[IMAGEN]", True)])
    buf = io.BytesIO()
    tapa.save(buf, "JPEG" if formato.upper() in ("JPG", "JPEG") else "PNG")
    return buf.getvalue()


def texto_de_imagen(datos: bytes) -> str:
    img = ocr.preparar(Image.open(io.BytesIO(datos)))
    if img.width < 200 or img.height < 60:
        return ""
    return ModeloPagina(ocr.palabras(img)).armar().texto


def anonimizar_imagen(an: Analisis, reg: Registro, destino: Path, op: Opciones) -> Resultado:
    res = Resultado(an.ruta, avisos=list(an.avisos))
    img = _abrir_imagen(an.ruta)
    total = len(an.datos)
    escala = op.dpi / 72
    ext = an.ruta.suffix.lower()
    con_pdf = op.pdf_de_imagenes or total > 1
    ruta_pdf = destino.with_name(destino.stem + "_OCR.pdf")
    escritor = _Escritor(ruta_pdf) if con_pdf else None
    textos: list[list[str]] = []
    for n, (cuadro, modelo) in enumerate(zip(_cuadros(img), an.datos), 1):
        comprobar_cancelado(op)
        op.progreso(f"{an.ruta.name}: anonimizando imagen {n} de {total}", n / max(1, total))
        if modelo.giro:
            cuadro = cuadro.rotate(-modelo.giro, expand=True)
        trazos = calcular_trazos(modelo, reg, contar=True)
        res.reemplazos += sum(t.tachado and bool(t.texto) for t in trazos)
        trazos += _marcas_visuales(cuadro, modelo, reg, res)
        if op.word_editable:
            textos.append(renglones(trazos))
        tachada = tachar(cuadro, trazos)
        if total == 1:
            formato = {".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF", ".tiff": "TIFF", ".bmp": "BMP",
                       ".webp": "WEBP"}.get(ext, "PNG")
            if ext == ".gif":
                destino = destino.with_suffix(".png")
            if formato == "JPEG":
                tachada.convert("RGB").save(destino, "JPEG", quality=92)
            else:
                tachada.save(destino, formato)
            res.salidas.append(destino)
        if escritor:
            escritor.agregar(tachada, trazos, escala)
    if escritor:
        escritor.cerrar()
        res.salidas.append(ruta_pdf)
        verificar_pdf(ruta_pdf, reg, res, an.datos)
    if op.word_editable:
        res.salidas.append(_guardar_word(destino.with_name(destino.stem + "_texto.docx"), textos))
    if total > 1:
        res.avisos.append(f"La imagen tenía {total} páginas: el resultado se entrega como un solo PDF con OCR.")
    return res
