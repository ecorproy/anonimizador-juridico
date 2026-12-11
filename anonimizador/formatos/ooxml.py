"""Word, PowerPoint y Excel (.docx, .pptx, .xlsx y sus variantes con macros o plantilla).

Se trabaja sobre el XML del paquete para alcanzar todo lo que guarda texto: cuerpo, tablas,
encabezados, pies, notas al pie, comentarios, cambios controlados, cuadros de texto, notas del
orador, hojas de cálculo, metadatos, imágenes incrustadas y documentos incrustados.
Los reemplazos respetan el formato de cada fragmento.
"""
from __future__ import annotations

import io
import logging
import re
import shutil
import zipfile
from pathlib import Path

from lxml import etree

from ..detector import Registro, sin_etiquetas, solo_digitos
from .base import Analisis, ErrorFormato, Opciones, Resultado, comprobar_cancelado

log = logging.getLogger(__name__)

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
CONTENEDORES = {f"{{{W}}}p", f"{{{A}}}p", f"{{{X}}}si", f"{{{X}}}is", f"{{{X}}}text"}
TEXTOS = {f"{{{W}}}t", f"{{{W}}}delText", f"{{{W}}}instrText", f"{{{A}}}t", f"{{{X}}}t"}
ATRIB_TEXTO = {"descr", "title", "instr", "userId"}
ATRIB_AUTOR = {"author", "initials"}
RX_MEDIA = re.compile(r"^(?:word|ppt|xl)/media/[^/]+\.(png|jpe?g)$|^docProps/thumbnail\.(png|jpe?g)$", re.I)
RX_INCRUSTADO = re.compile(r"^(?:word|ppt|xl)/embeddings/[^/]+\.(docx|xlsx|pptx|docm|xlsm|pptm)$", re.I)
CABECERAS_TEL = re.compile(r"(?i)tel|cel|m[óo]vil|fono|whats")
CABECERAS_CED = re.compile(r"(?i)c[ée]d|ident|dimex|pasaporte|documento")
EXT_OOXML = {".docx", ".docm", ".dotx", ".pptx", ".pptm", ".potx", ".xlsx", ".xlsm", ".xltx"}


def _abrir(fuente) -> zipfile.ZipFile:
    """`fuente` es la ruta del archivo (se lee por partes, sirve para archivos enormes) o sus bytes."""
    try:
        return zipfile.ZipFile(io.BytesIO(fuente) if isinstance(fuente, bytes) else fuente)
    except zipfile.BadZipFile as exc:
        raise ErrorFormato("El archivo está dañado o es de una versión antigua (.doc/.ppt/.xls). "
                           "Ábralo y guárdelo como .docx, .pptx o .xlsx.") from exc


def _xml(datos: bytes):
    return etree.fromstring(datos, parser=etree.XMLParser(huge_tree=True, resolve_entities=False, no_network=True))


def _parrafos(raiz) -> list[list]:
    grupos: dict = {}
    for el in raiz.iter(*TEXTOS):
        dueño = el.getparent()
        while dueño is not None and dueño.tag not in CONTENEDORES:
            dueño = dueño.getparent()
        grupos.setdefault(dueño if dueño is not None else el, []).append(el)
    return list(grupos.values())


def _columna(ref: str) -> str:
    return re.sub(r"\d", "", ref or "")


def _cadenas_compartidas(z: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    raiz = _xml(z.read("xl/sharedStrings.xml"))
    return ["".join(t.text or "" for t in si.iter(f"{{{X}}}t")) for si in raiz.iter(f"{{{X}}}si")]


def _numeros_con_cabecera(z: zipfile.ZipFile, nombre: str, compartidas: list[str]) -> list[str]:
    """En Excel, los números de columnas tituladas «Teléfono», «Cédula»... se pasan al detector con su contexto."""
    raiz = _xml(z.read(nombre))
    cabeceras, lineas = {}, []
    for fila in raiz.iter(f"{{{X}}}row"):
        for c in fila.iter(f"{{{X}}}c"):
            v = c.find(f"{{{X}}}v")
            if v is None or v.text is None:
                continue
            col = _columna(c.get("r"))
            if c.get("t") == "s" and v.text.isdigit() and int(v.text) < len(compartidas):
                cabeceras.setdefault(col, compartidas[int(v.text)])
            elif c.get("t") in (None, "n") and re.fullmatch(r"\d{8,12}(?:\.0)?", v.text):
                titulo = cabeceras.get(col, "")
                numero = v.text.split(".")[0]
                if CABECERAS_TEL.search(titulo):
                    lineas.append(f"teléfono {numero}")
                elif CABECERAS_CED.search(titulo):
                    lineas.append(("DIMEX " if len(numero) > 9 else "cédula ") + numero)
    return lineas


def extraer(fuente, op: Opciones, texto_de_imagen) -> tuple[str, list[str]]:
    z = _abrir(fuente)
    partes, avisos = [], []
    compartidas = _cadenas_compartidas(z)
    for nombre in z.namelist():
        comprobar_cancelado(op)
        if nombre.endswith(".xml") or nombre.endswith(".rels"):
            raiz = _xml(z.read(nombre))
            for grupo in _parrafos(raiz):
                partes.append("".join(el.text or "" for el in grupo))
            for el in raiz.iter():
                for k, v in el.attrib.items():
                    if etree.QName(k).localname in ATRIB_TEXTO | {"Target"} and v:
                        partes.append(v)
            if re.match(r"xl/worksheets/sheet\d+\.xml$", nombre):
                partes.extend(_numeros_con_cabecera(z, nombre, compartidas))
        elif RX_MEDIA.match(nombre) and op.ocr_disponible:
            op.progreso(f"Leyendo imagen interna {nombre.rsplit('/', 1)[-1]}")
            partes.append(texto_de_imagen(z.read(nombre)))
        elif RX_INCRUSTADO.match(nombre):
            sub, sub_avisos = extraer(z.read(nombre), op, texto_de_imagen)
            partes.append(sub)
            avisos += sub_avisos
        elif nombre.startswith(("word/embeddings/", "ppt/embeddings/", "xl/embeddings/")):
            avisos.append(f"Objeto incrustado no revisable: {nombre.rsplit('/', 1)[-1]}. Revíselo a mano.")
    if not op.ocr_disponible and any(RX_MEDIA.match(n) for n in z.namelist()):
        avisos.append("El documento tiene imágenes y no se leyó su texto: falta Tesseract.")
    return "\n".join(p for p in partes if p), avisos


def _reemplazar_grupo(grupo: list, reg: Registro) -> int:
    textos = [el.text or "" for el in grupo]
    completo = "".join(textos)
    hallados = reg.encontrar(completo)
    if not hallados:
        return 0
    inicio_de = {s: ent for s, _e, ent in hallados}
    dentro = [False] * len(completo)
    for s, e, _ent in hallados:
        for i in range(s, e):
            dentro[i] = True
        _ent.conteo += 1
    g = 0
    for el, t in zip(grupo, textos):
        nuevo = []
        for c in t:
            if g in inicio_de:
                nuevo.append(inicio_de[g].etiqueta)
            if not dentro[g]:
                nuevo.append(c)
            g += 1
        el.text = "".join(nuevo)
        if etree.QName(el).namespace in (W, X):
            el.set(f"{{{XML_NS}}}space", "preserve")
    return len(hallados)


def _anonimizar_xml(nombre: str, datos: bytes, reg: Registro, compartidas_ok: bool) -> tuple[bytes, int]:
    raiz = _xml(datos)
    cambios = 0
    for grupo in _parrafos(raiz):
        cambios += _reemplazar_grupo(grupo, reg)
    es_autores = re.search(r"(commentAuthors|authors|people)\.xml$", nombre) is not None
    for el in raiz.iter():
        if not isinstance(el.tag, str):
            continue
        for k, v in list(el.attrib.items()):
            local = etree.QName(k).localname
            if local in ATRIB_AUTOR or (es_autores and local == "name"):
                el.set(k, "A" if local == "initials" else "Autor")
            elif local in ATRIB_TEXTO and v:
                nuevo = reg.reemplazar(v)
                if nuevo != v:
                    el.set(k, nuevo)
                    cambios += 1
            elif local == "Target" and el.get("TargetMode") == "External" and reg.encontrar(v):
                el.set(k, "mailto:anonimizado" if v.lower().startswith("mailto:") else "https://anonimizado.invalid/")
                cambios += 1
    if nombre == "docProps/core.xml":
        for el in raiz.iter():
            if etree.QName(el).localname in ("creator", "lastModifiedBy"):
                el.text = "Anonimizado"
            elif el.text and etree.QName(el).localname in ("title", "subject", "description", "keywords"):
                el.text = reg.reemplazar(el.text)
    elif nombre == "docProps/app.xml":
        for el in raiz.iter():
            if etree.QName(el).localname in ("Company", "Manager"):
                el.text = ""
    elif nombre == "docProps/custom.xml":
        for el in raiz.iter():
            if el.text and etree.QName(el).localname == "lpwstr":
                el.text = reg.reemplazar(el.text)
    elif compartidas_ok and re.match(r"xl/worksheets/sheet\d+\.xml$", nombre):
        cambios += _numeros_excel(raiz, reg)
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True), cambios


def _numeros_excel(raiz, reg: Registro) -> int:
    cambios = 0
    for c in raiz.iter(f"{{{X}}}c"):
        if c.get("t") not in (None, "n"):
            continue
        v = c.find(f"{{{X}}}v")
        if v is None or not v.text or not re.fullmatch(r"\d{6,15}(?:\.0)?", v.text):
            continue
        hallados = reg.encontrar(solo_digitos(v.text.split(".")[0]))
        if not hallados:
            continue
        c.remove(v)
        c.set("t", "inlineStr")
        is_ = etree.SubElement(c, f"{{{X}}}is")
        etree.SubElement(is_, f"{{{X}}}t").text = hallados[0][2].etiqueta
        hallados[0][2].conteo += 1
        cambios += 1
    return cambios


def anonimizar_paquete(fuente, salida, reg: Registro, op: Opciones, tachar_imagen) -> tuple[int, list[str]]:
    """Copia el paquete `fuente` en `salida` (ruta o archivo abierto) con los reemplazos hechos."""
    z = _abrir(fuente)
    cambios, avisos = 0, []
    miembros = z.infolist()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as nz:
        for n, info in enumerate(miembros, 1):
            comprobar_cancelado(op)
            nombre = info.filename
            op.progreso(f"Revisando {nombre.rsplit('/', 1)[-1]}", n / max(1, len(miembros)))
            nuevo = zipfile.ZipInfo(nombre, date_time=(1980, 1, 1, 0, 0, 0))
            nuevo.compress_type = zipfile.ZIP_DEFLATED
            nuevo.external_attr = info.external_attr
            es_xml = nombre.endswith(".xml") or nombre.endswith(".rels")
            tapar = RX_MEDIA.match(nombre) and reg.tachar_imagenes
            if not (es_xml or tapar or RX_INCRUSTADO.match(nombre) or (RX_MEDIA.match(nombre) and op.ocr_disponible)):
                # lo que no lleva texto (videos, audio, fuentes) se copia por partes, sin cargarlo en memoria
                nuevo.compress_type = info.compress_type
                with z.open(info) as origen, nz.open(nuevo, "w", force_zip64=info.file_size > 2**31) as destino:
                    shutil.copyfileobj(origen, destino, 1024 * 1024)
                continue
            contenido = z.read(nombre)
            if es_xml:
                if nombre != "[Content_Types].xml":
                    contenido, n = _anonimizar_xml(nombre, contenido, reg, True)
                    cambios += n
            elif tapar:
                from .pdf_img import imagen_tapada
                contenido = imagen_tapada(contenido, nombre.rsplit(".", 1)[-1])
                cambios += 1
            elif RX_MEDIA.match(nombre):
                contenido, k = tachar_imagen(contenido, reg, nombre.rsplit(".", 1)[-1])
                cambios += k
            else:
                interno = io.BytesIO()
                k, sub = anonimizar_paquete(contenido, interno, reg, op, tachar_imagen)
                contenido = interno.getvalue()
                cambios += k
                avisos += sub
            nz.writestr(nuevo, contenido)
    return cambios, avisos


def analizar(ruta: Path, op: Opciones, texto_de_imagen) -> Analisis:
    op.progreso(f"{ruta.name}: leyendo texto, comentarios, metadatos e imágenes")
    texto, avisos = extraer(ruta, op, texto_de_imagen)
    return Analisis(ruta, texto=texto, avisos=avisos)


def anonimizar(an: Analisis, reg: Registro, destino: Path, op: Opciones, tachar_imagen) -> Resultado:
    res = Resultado(an.ruta, avisos=list(an.avisos))
    res.reemplazos, sub = anonimizar_paquete(an.ruta, destino, reg, op, tachar_imagen)
    res.avisos += [a for a in sub if a not in res.avisos]
    res.salidas.append(destino)
    texto, _ = extraer(destino, Opciones(ocr_disponible=False), lambda _b: "")
    res.residuos = len(reg.encontrar(sin_etiquetas(texto)))
    return res
