"""Rostros, firmas manuscritas y sellos en páginas escaneadas y fotografías, sin internet.

- Rostros: detector YuNet (OpenCV Zoo, licencia MIT), ejecutado con ONNX Runtime (licencia MIT). Reconoce
  rostros de frente, inclinados y pequeños. El modelo es el original con la entrada de tamaño libre.
- Firmas y sellos: en una página escaneada, la tinta que no forma parte del texto leído por OCR
  (trazos sueltos, garabatos, sellos redondos) se marca para taparla. Las líneas de tablas y subrayados
  se descartan por su forma.
Ninguna de las dos es perfecta: por eso la guía conserva la revisión a ojo.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image

from .ocr import Palabra

log = logging.getLogger(__name__)
MODELOS = Path(__file__).resolve().parent
UMBRAL_ROSTRO = 0.6
SOLAPE_NMS = 0.3


def disponible() -> bool:
    import importlib.util
    return importlib.util.find_spec("onnxruntime") is not None and importlib.util.find_spec("numpy") is not None


@lru_cache(maxsize=1)
def _sesion():
    import onnxruntime as ort
    opciones = ort.SessionOptions()
    opciones.log_severity_level = 3
    return ort.InferenceSession(str(MODELOS / "rostros_yunet_2023mar.onnx"), opciones,
                                providers=["CPUExecutionProvider"])


def _supresion(cajas, puntajes, umbral: float) -> list[int]:
    """Supresión de no máximos: de cajas casi iguales queda la de mayor puntaje."""
    import numpy as np
    orden = np.argsort(-puntajes)
    area = (cajas[:, 2] - cajas[:, 0]) * (cajas[:, 3] - cajas[:, 1])
    quedan = []
    while orden.size:
        i, resto = orden[0], orden[1:]
        quedan.append(int(i))
        ancho = np.clip(np.minimum(cajas[i, 2], cajas[resto, 2]) - np.maximum(cajas[i, 0], cajas[resto, 0]), 0, None)
        alto = np.clip(np.minimum(cajas[i, 3], cajas[resto, 3]) - np.maximum(cajas[i, 1], cajas[resto, 1]), 0, None)
        comun = ancho * alto
        orden = resto[comun / (area[i] + area[resto] - comun) <= umbral]
    return quedan


def rostros(img: Image.Image) -> list[tuple[float, float, float, float]]:
    """Cajas (x0, y0, x1, y1) de rostros, en píxeles de `img`."""
    import numpy as np
    rgb = img.convert("RGB")
    escala = min(1.0, 1600 / max(rgb.size))
    if escala < 1.0:
        rgb = rgb.resize((max(1, round(rgb.width * escala)), max(1, round(rgb.height * escala))), Image.BOX)
    bgr = np.asarray(rgb, dtype=np.float32)[:, :, ::-1]
    alto, ancho = bgr.shape[:2]
    alto_r, ancho_r = (alto + 31) // 32 * 32, (ancho + 31) // 32 * 32  # la red pide múltiplos de 32
    entrada = np.zeros((1, 3, alto_r, ancho_r), np.float32)
    entrada[0, :, :alto, :ancho] = bgr.transpose(2, 0, 1)
    sesion = _sesion()
    salida = dict(zip((o.name for o in sesion.get_outputs()), sesion.run(None, {"input": entrada})))
    cajas, puntajes = [], []
    for paso in (8, 16, 32):
        columnas = ancho_r // paso
        n = (alto_r // paso) * columnas
        fila, col = np.divmod(np.arange(n), columnas)
        cls = np.clip(salida[f"cls_{paso}"][0, :, 0], 0, 1)
        obj = np.clip(salida[f"obj_{paso}"][0, :, 0], 0, 1)
        b = salida[f"bbox_{paso}"][0]
        cx, cy = (col + b[:, 0]) * paso, (fila + b[:, 1]) * paso
        w, h = np.exp(b[:, 2]) * paso, np.exp(b[:, 3]) * paso
        cajas.append(np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], 1))
        puntajes.append(np.sqrt(cls * obj))
    cajas, puntajes = np.concatenate(cajas), np.concatenate(puntajes)
    buenos = puntajes >= UMBRAL_ROSTRO
    cajas, puntajes = cajas[buenos], puntajes[buenos]
    hallados = []
    for i in _supresion(cajas, puntajes, SOLAPE_NMS):
        x0, y0, x1, y1 = (float(v) / escala for v in cajas[i])
        w, h = x1 - x0, y1 - y0
        # se agranda: cabello, orejas y mentón también identifican
        hallados.append((x0 - 0.25 * w, y0 - 0.35 * h, x1 + 0.25 * w, y1 + 0.25 * h))
    return _unir(hallados, 0.3)


def _otsu(gris) -> int:
    import numpy as np
    hist = np.bincount(gris.ravel(), minlength=256).astype(np.float64)
    prob = hist / max(1.0, hist.sum())
    w0 = np.cumsum(prob)
    mu = np.cumsum(prob * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        entre = (mu[-1] * w0 - mu) ** 2 / (w0 * (1 - w0))
    return int(np.nanargmax(entre))


def _componentes(grilla) -> list[tuple[int, int, int, int]]:
    """Cajas (fila0, col0, fila1, col1) de las zonas conectadas (8 vecinos) de una grilla booleana."""
    import numpy as np
    vistas = np.zeros_like(grilla)
    alto, ancho = grilla.shape
    cajas = []
    for f0, c0 in zip(*np.nonzero(grilla)):
        if vistas[f0, c0]:
            continue
        vistas[f0, c0] = True
        pila, caja = [(f0, c0)], [f0, c0, f0, c0]
        while pila:
            f, c = pila.pop()
            caja = [min(caja[0], f), min(caja[1], c), max(caja[2], f), max(caja[3], c)]
            for df in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    g, h = f + df, c + dc
                    if 0 <= g < alto and 0 <= h < ancho and grilla[g, h] and not vistas[g, h]:
                        vistas[g, h] = True
                        pila.append((g, h))
        cajas.append(tuple(int(v) for v in caja))
    return cajas


def tinta_suelta(img: Image.Image, palabras: list[Palabra]) -> list[tuple[float, float, float, float]]:
    """Firmas, rúbricas y sellos: manchas de tinta que el OCR no reconoció como texto."""
    import numpy as np
    gris = np.asarray(img.convert("L"))
    alto, ancho = gris.shape
    tinta = gris <= _otsu(gris)
    margen = max(4, int(alto * 0.004))
    # se borra el texto ya leído; lo que el OCR leyó con poca confianza (garabatos de una firma) no cuenta como texto
    for p in (q for q in palabras if q.conf >= 60 and sum(ch.isalnum() for ch in q.texto) >= max(1, len(q.texto) // 2)):
        tinta[max(0, int(p.y0) - margen):max(0, int(p.y1) + margen + 1),
              max(0, int(p.x0) - margen):max(0, int(p.x1) + margen + 1)] = False
    # apertura 2 × 2: se quitan los puntos de polvo
    nucleo = tinta[:-1, :-1] & tinta[1:, :-1] & tinta[:-1, 1:] & tinta[1:, 1:]
    limpia = np.zeros_like(tinta)
    for df, dc in ((0, 0), (1, 0), (0, 1), (1, 1)):
        limpia[df:alto - 1 + df, dc:ancho - 1 + dc] |= nucleo
    tinta = limpia
    # los trazos cercanos se unen: grilla de celdas y una celda de vecindad
    union = max(9, alto // 120)
    celda = max(2, union // 2)
    filas, cols = -(-alto // celda), -(-ancho // celda)
    relleno = np.zeros((filas * celda, cols * celda), bool)
    relleno[:alto, :ancho] = tinta
    grilla = relleno.reshape(filas, celda, cols, celda).any(axis=(1, 3))
    cajas = []
    for f0, c0, f1, c1 in _componentes(grilla):
        y0, x0 = f0 * celda, c0 * celda
        recorte = tinta[y0:(f1 + 1) * celda, x0:(c1 + 1) * celda]
        ys, xs = np.nonzero(recorte.any(axis=1))[0], np.nonzero(recorte.any(axis=0))[0]
        if not ys.size:
            continue
        medio = union // 2  # como si la tinta se hubiera engrosado para unirla
        y, x = max(0, y0 + int(ys[0]) - medio), max(0, x0 + int(xs[0]) - medio)
        h = min(alto, y0 + int(ys[-1]) + medio + 1) - y
        w = min(ancho, x0 + int(xs[-1]) + medio + 1) - x
        if w < ancho * 0.03 or h < alto * 0.012:
            continue  # muy chico: una coma, una mancha
        if w > ancho * 0.85 or h > alto * 0.5:
            continue  # bordes de página o marcos
        if h < alto * 0.02 and w > h * 12:
            continue  # subrayados y líneas de tabla
        densidad = float(tinta[y:y + h, x:x + w].mean())
        if densidad < 0.015 or densidad > 0.6:
            continue  # casi vacío, o un bloque sólido (foto, sombra de escáner)
        cajas.append((float(x), float(y), float(x + w), float(y + h)))
    return _unir(cajas, 0.0)


def _unir(cajas, solape: float):
    cajas = sorted(cajas)
    salida: list[list[float]] = []
    for c in cajas:
        for s in salida:
            ix = min(s[2], c[2]) - max(s[0], c[0])
            iy = min(s[3], c[3]) - max(s[1], c[1])
            menor = max(1.0, min((c[2] - c[0]) * (c[3] - c[1]), (s[2] - s[0]) * (s[3] - s[1])))
            if ix > 0 and iy > 0 and ix * iy >= solape * menor:
                s[0], s[1], s[2], s[3] = min(s[0], c[0]), min(s[1], c[1]), max(s[2], c[2]), max(s[3], c[3])
                break
        else:
            salida.append(list(c))
    return [tuple(s) for s in salida]
