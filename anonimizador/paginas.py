"""Páginas como imagen: texto con posiciones, tachado con etiqueta y capa de texto invisible.

Se usa para PDF e imágenes. La página de salida es la imagen ya tachada más una capa de texto
completa (la del OCR o la digital), así que el PDF resultante se puede buscar y copiar en todas
sus páginas y no conserva ningún rastro del texto original.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .detector import NUMERICOS, Registro, normalizar, solo_digitos
from .nombres import NO_NOMBRE
from .ocr import Palabra

RELLENO = (232, 232, 232)
TINTA = (0, 0, 0)


@dataclass
class ModeloPagina:
    palabras: list[Palabra]
    giro: int = 0                      # grados aplicados a la imagen antes del OCR
    imagenes: list = field(default_factory=list)  # logos, sellos y fotos dentro de una página digital (px)
    texto: str = ""
    posiciones: list[tuple[int, int]] = field(default_factory=list)

    def armar(self) -> "ModeloPagina":
        partes, pos, linea_actual, cursor = [], [], None, 0
        for p in self.palabras:
            if linea_actual is not None:
                sep = " " if p.linea == linea_actual else "\n"
                partes.append(sep)
                cursor += 1
            linea_actual = p.linea
            pos.append((cursor, cursor + len(p.texto)))
            partes.append(p.texto)
            cursor += len(p.texto)
        self.texto, self.posiciones = "".join(partes), pos
        return self


_CONFUSIONES = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "l": "1", "I": "1", "i": "1", "|": "1",
                              "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "g": "9"})


def _distancia(a: str, b: str, tope: int) -> int:
    if abs(len(a) - len(b)) > tope:
        return tope + 1
    previa = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        actual = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            actual[j] = min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + (ca != cb))
        if min(actual) > tope:
            return tope + 1
        previa = actual
    return previa[-1]


def formas_sensibles(reg: Registro) -> list[tuple[str, str, object]]:
    """Formas contra las que se comparan, con tolerancia, las palabras leídas por OCR."""
    formas = []
    for e in reg.activas():
        if e.tipo == "PERSONA":
            for v in e.variantes | e.sueltas:
                for t in normalizar(v).split():
                    if len(t) >= 5 and t not in NO_NOMBRE:
                        formas.append(("nombre", t, e))
        else:
            for v in e.variantes:
                d = solo_digitos(v)
                if e.tipo in NUMERICOS and len(d) >= 8:
                    formas.append(("numero", d, e))
                elif " " not in v.strip() and len(v) >= 6:
                    formas.append(("texto", normalizar(v), e))
    return formas


def coincidencia_difusa(palabra: str, formas) -> object | None:
    limpia = palabra.strip(".,;:()[]{}\"'«»")
    if len(limpia) < 5:
        return None
    norm = normalizar(limpia)
    numero = re.sub(r"[\s.\-]", "", limpia.translate(_CONFUSIONES))
    for clase, forma, ent in formas:
        if clase == "numero":
            if numero.isdigit() and _distancia(numero, forma, 1) <= 1:
                return ent
        elif clase == "texto":
            if _distancia(norm, forma, max(1, len(forma) // 8)) <= max(1, len(forma) // 8):
                return ent
        elif limpia[0].isupper() and _distancia(norm, forma, 1 if len(forma) < 10 else 2) <= (1 if len(forma) < 10 else 2):
            return ent
    return None


@dataclass
class Trazo:
    caja: tuple[float, float, float, float]
    texto: str
    tachado: bool
    linea: tuple = ()  # renglón al que pertenece (para armar el Word editable)


def calcular_trazos(modelo: ModeloPagina, reg: Registro, contar: bool = False) -> list[Trazo]:
    """Convierte la página en una lista de trozos: palabras intactas y bloques con etiqueta."""
    hallados = reg.encontrar(modelo.texto)
    tocadas: dict[int, list] = {}
    for n, (s, e, ent) in enumerate(hallados):
        if contar:
            ent.conteo += 1
        for i, (a, b) in enumerate(modelo.posiciones):
            if a < e and b > s:
                tocadas.setdefault(n, []).append(i)
    usadas = {i for idx in tocadas.values() for i in idx}
    en_posicion: dict[int, list[Trazo]] = {}
    for n, idx in tocadas.items():
        s, e, ent = hallados[n]
        por_linea: dict[tuple, list[int]] = {}
        for i in idx:
            por_linea.setdefault(modelo.palabras[i].linea, []).append(i)
        grupos = list(por_linea.values())
        for g, idxs in enumerate(grupos):
            ps = [modelo.palabras[i] for i in idxs]
            caja = (min(p.x0 for p in ps), min(p.y0 for p in ps), max(p.x1 for p in ps), max(p.y1 for p in ps))
            texto = ""
            if g == 0:
                a0, _ = modelo.posiciones[idxs[0]]
                texto += modelo.texto[a0:s] if a0 < s else ""
                texto += ent.etiqueta
            if g == len(grupos) - 1:
                _, b1 = modelo.posiciones[idxs[-1]]
                texto += modelo.texto[e:b1] if b1 > e else ""
            en_posicion.setdefault(idxs[0], []).append(Trazo(caja, texto, True, modelo.palabras[idxs[0]].linea))
    formas = formas_sensibles(reg)
    previo = None
    for i, p in enumerate(modelo.palabras):
        if i in usadas or p.linea[0] != "o":
            previo = None
            continue
        ent = coincidencia_difusa(p.texto, formas)
        if ent is None:
            previo = None
            continue
        usadas.add(i)
        if previo is not None and previo[0] is ent and modelo.palabras[previo[1]].linea == p.linea:
            t = previo[2]
            t.caja = (t.caja[0], min(t.caja[1], p.y0), max(t.caja[2], p.x1), max(t.caja[3], p.y1))
        else:
            if contar:
                ent.conteo += 1
            t = Trazo((p.x0, p.y0, p.x1, p.y1), ent.etiqueta, True, p.linea)
            en_posicion.setdefault(i, []).append(t)
        previo = (ent, i, t)
    trazos = []
    for i, p in enumerate(modelo.palabras):
        trazos.extend(en_posicion.get(i, []))
        if i not in usadas:
            trazos.append(Trazo((p.x0, p.y0, p.x1, p.y1), p.texto, False, p.linea))
    return trazos


@lru_cache(maxsize=1)
def _ruta_fuente() -> str | None:
    for c in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if Path(c).is_file():
            return c
    return None


@lru_cache(maxsize=256)
def _fuente(tam: int):
    ruta = _ruta_fuente()
    return ImageFont.truetype(ruta, tam) if ruta else ImageFont.load_default(size=tam)


def tachar(img: Image.Image, trazos: list[Trazo]) -> Image.Image:
    img = img.convert("RGB") if img.mode != "RGB" else img.copy()
    dib = ImageDraw.Draw(img)
    for t in trazos:
        if not t.tachado:
            continue
        x0, y0, x1, y1 = t.caja
        alto = max(8.0, y1 - y0)
        pad = max(1.0, alto * 0.12)
        dib.rectangle((x0 - pad, y0 - pad, x1 + pad, y1 + pad), fill=RELLENO)
        if not t.texto:
            continue
        tam = int(min(alto * 0.95, 90))  # un logo grande no lleva una etiqueta gigante
        while tam > 8 and _fuente(tam).getlength(t.texto) > (x1 - x0) + 2 * pad:
            tam -= 1
        fuente = _fuente(max(tam, 8))
        caja_txt = dib.textbbox((0, 0), t.texto, font=fuente)
        y = y0 + (alto - (caja_txt[3] - caja_txt[1])) / 2 - caja_txt[1]
        x = x0 if alto < 120 else x0 + max(0.0, ((x1 - x0) - (caja_txt[2] - caja_txt[0])) / 2)
        dib.text((x, y), t.texto, fill=TINTA, font=fuente)
    return img


def renglones(trazos: list[Trazo]) -> list[str]:
    """Texto de la página ya anonimizada, renglón por renglón (para el Word editable)."""
    salida, actual, linea = [], [], None
    for t in trazos:
        if not t.linea or not t.texto:
            continue
        if linea is not None and t.linea != linea:
            salida.append(" ".join(actual))
            actual = []
        linea = t.linea
        actual.append(t.texto)
    if actual:
        salida.append(" ".join(actual))
    return salida


def es_gris(img: Image.Image) -> bool:
    muestra = img.convert("RGB").resize((64, 64))
    return all(max(px) - min(px) < 12 for px in muestra.getdata())


def jpeg(img: Image.Image, calidad: int = 80) -> bytes:
    buf = io.BytesIO()
    (img.convert("L") if es_gris(img) else img.convert("RGB")).save(buf, "JPEG", quality=calidad, optimize=False)
    return buf.getvalue()
