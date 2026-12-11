"""Coordina el lote: leer archivos, detectar datos, anonimizar, verificar y dejar bitácora."""
from __future__ import annotations

import csv
import dataclasses
import datetime as dt
import hashlib
import tempfile
import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import ocr
from .convertir import DESTINO, convertible, convertir
from .detector import TIPOS, Registro, detectar
from .formatos import ooxml, pdf_img, rtf_texto
from .formatos.base import Analisis, Cancelado, ErrorFormato, Opciones, Resultado

log = logging.getLogger(__name__)
VERSION = "3.0"

EXTENSIONES = sorted(ooxml.EXT_OOXML | pdf_img.EXT_IMAGEN | rtf_texto.EXT_TEXTO | {".pdf", ".rtf"} | set(DESTINO))


def _formato(ruta: Path):
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        return pdf_img.analizar_pdf, pdf_img.anonimizar_pdf
    if ext in pdf_img.EXT_IMAGEN:
        return pdf_img.analizar_imagen, pdf_img.anonimizar_imagen
    if ext in ooxml.EXT_OOXML:
        return ((lambda r, op: ooxml.analizar(r, op, pdf_img.texto_de_imagen)),
                (lambda a, reg, d, op: ooxml.anonimizar(a, reg, d, op, pdf_img.tachar_imagen_suelta)))
    if ext == ".rtf":
        return rtf_texto.analizar_rtf, rtf_texto.anonimizar_rtf
    if ext in rtf_texto.EXT_TEXTO:
        return rtf_texto.analizar_texto, rtf_texto.anonimizar_texto
    raise ErrorFormato(f"Formato {ext or 'sin extensión'} no admitido.")


@dataclass
class Lote:
    archivos: list[Path]
    opciones: Opciones = field(default_factory=Opciones)
    registro: Registro = field(default_factory=Registro)
    analisis: dict[Path, Analisis] = field(default_factory=dict)
    errores: dict[Path, str] = field(default_factory=dict)
    resultados: list[Resultado] = field(default_factory=list)

    def _por_archivo(self, rutas: list[Path]):
        """Opciones para cada archivo, con el avance escalado al lote entero según el tamaño de cada archivo."""
        pesos = [max(1, r.stat().st_size if r.exists() else 1) for r in rutas]
        total, acumulado = sum(pesos), 0
        base = self.opciones.progreso
        for ruta, peso in zip(rutas, pesos):
            inicio = acumulado

            def avance(mensaje, fraccion=None, _i=inicio, _p=peso):
                base(mensaje, None if fraccion is None else (_i + fraccion * _p) / total)

            yield ruta, dataclasses.replace(self.opciones, progreso=avance)
            acumulado += peso

    def analizar(self, nlp=None) -> Registro:
        self.opciones.ocr_disponible = ocr.disponible()
        self.analisis.clear()
        self.errores.clear()
        for ruta, op in self._por_archivo(self.archivos):
            try:
                leer, aviso = ruta, None
                if convertible(ruta):
                    op.progreso(f"{ruta.name}: convirtiendo a formato actual")
                    leer, programa = convertir(ruta, Path(tempfile.mkdtemp(prefix="convertido_")))
                    aviso = f"Se convirtió de {ruta.suffix} a {leer.suffix} con {programa} para poder leerlo."
                funcion, _ = _formato(leer)
                self.analisis[ruta] = funcion(leer, op)
                if aviso:
                    self.analisis[ruta].avisos.append(aviso)
            except Cancelado:
                raise
            except ErrorFormato as exc:
                self.errores[ruta] = str(exc)
            except (OSError, ValueError, RuntimeError) as exc:
                log.exception("Fallo al leer %s", ruta)
                self.errores[ruta] = f"No se pudo leer el archivo: {exc}"
        for ruta, an in self.analisis.items():
            self.opciones.progreso(f"Buscando datos personales en {ruta.name}")
            detectar(an.texto, self.registro, nlp)
            detectar(ruta.stem.replace("_", " "), self.registro, nlp)
        self.registro.completar_variantes()
        self.registro.ordenar_por_aparicion("\n".join(a.texto for a in self.analisis.values()))
        return self.registro

    def ocurrencias(self, ent, maximo: int = 6) -> list[dict]:
        """Las primeras apariciones de un dato, con su frase, para decidir con el contexto a la vista."""
        salida = []
        for indice, (ruta, an) in enumerate(self.analisis.items()):
            paginas = an.datos if isinstance(an.datos, list) and an.datos and hasattr(an.datos[0], "palabras") else None
            textos = [m.texto for m in paginas] if paginas else [an.texto]
            for n, texto in enumerate(textos):
                for s, e in self.registro.buscar(ent, texto):
                    antes = texto[max(0, s - 70):s].replace("\n", " ")
                    despues = texto[e:e + 70].replace("\n", " ")
                    salida.append({"archivo": ruta.name, "indice": indice, "pagina": n if paginas else None,
                                   "antes": ("…" if s > 70 else "") + antes, "dato": texto[s:e].replace("\n", " "),
                                   "despues": despues + ("…" if e + 70 < len(texto) else "")})
                    if len(salida) >= maximo:
                        return salida
        return salida

    def vista(self, ent, indice: int, pagina: int, dpi: int = 110) -> bytes:
        """Imagen PNG de una página con el dato resaltado (solo PDF e imágenes)."""
        import io
        from PIL import Image, ImageDraw
        ruta, an = list(self.analisis.items())[indice]
        modelo = an.datos[pagina]
        if an.ruta.suffix.lower() == ".pdf":
            from .pdfbase import DocumentoPDF
            with DocumentoPDF(an.ruta) as doc:
                hoja = doc.pagina(pagina)
                img = hoja.render(dpi)
            factor = dpi / hoja.dpi(self.opciones.dpi)
        else:
            from .formatos.pdf_img import _abrir_imagen, _cuadros
            img = next(c for i, c in enumerate(_cuadros(_abrir_imagen(an.ruta))) if i == pagina)
            factor = min(1.0, 1400 / max(img.size))
            img = img.resize((int(img.width * factor), int(img.height * factor)))
        if modelo.giro:
            img = img.rotate(-modelo.giro, expand=True)
        dibujo = ImageDraw.Draw(img, "RGBA")
        for s, e in self.registro.buscar(ent, modelo.texto):
            for (a, b), p in zip(modelo.posiciones, modelo.palabras):
                if a < e and b > s:
                    caja = [p.x0 * factor - 3, p.y0 * factor - 3, p.x1 * factor + 3, p.y1 * factor + 3]
                    dibujo.rectangle(caja, fill=(255, 214, 0, 90), outline=(180, 20, 20, 255), width=3)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG")
        return buf.getvalue()

    def profundizar(self) -> int:
        """Búsqueda profunda sobre el texto ya leído (sin repetir el OCR)."""
        from .profunda import busqueda_profunda
        nuevos = 0
        for ruta, an in self.analisis.items():
            self.opciones.progreso(f"Búsqueda profunda en {ruta.name}")
            nuevos += busqueda_profunda(an.texto, self.registro)
        self.registro.completar_variantes()
        self.registro.ordenar_por_aparicion("\n".join(a.texto for a in self.analisis.values()))
        return nuevos

    def anonimizar(self, carpeta: Path | None = None, guardar_clave: bool = False) -> Path:
        for e in self.registro.entidades:
            e.conteo = 0
        self.resultados.clear()
        destino_base = carpeta
        opciones = dict(self._por_archivo(list(self.analisis)))
        for ruta, an in self.analisis.items():
            salida_dir = destino_base or ruta.parent / "Anonimizados"
            salida_dir.mkdir(parents=True, exist_ok=True)
            destino = _nombre_libre(salida_dir, _nombre_seguro(self.registro.reemplazar(ruta.stem)) + "_ANONIMIZADO",
                                    an.ruta.suffix.lower())
            try:
                _, funcion = _formato(an.ruta)
                res = funcion(an, self.registro, destino, opciones[ruta])
                res.origen = ruta
                res.huellas = {ruta.name: huella(ruta)} | {s.name: huella(s) for s in res.salidas}
                self.resultados.append(res)
            except Cancelado:
                raise
            except ErrorFormato as exc:
                self.errores[ruta] = str(exc)
            except (OSError, ValueError, RuntimeError) as exc:
                log.exception("Fallo al anonimizar %s", ruta)
                self.errores[ruta] = f"No se pudo anonimizar: {exc}"
        carpeta_final = destino_base or (self.archivos[0].parent / "Anonimizados" if self.archivos else Path.cwd())
        carpeta_final.mkdir(parents=True, exist_ok=True)
        self._bitacora(carpeta_final, guardar_clave)
        return carpeta_final

    # ------------------------------------------------------------- bitácora
    def _bitacora(self, carpeta: Path, guardar_clave: bool) -> None:
        ahora = dt.datetime.now()
        sello = ahora.strftime("%Y-%m-%d_%H%M%S")
        activas = self.registro.activas()
        lineas = [
            "BITÁCORA DE ANONIMIZACIÓN",
            f"Fecha y hora: {ahora.strftime('%d/%m/%Y %H:%M:%S')}",
            f"Herramienta: Anonimizador Jurídico {VERSION}, procesamiento local, sin envío de datos a terceros.",
            f"Equipo: {os.environ.get('COMPUTERNAME', 'no indicado')} · Usuario: {os.environ.get('USERNAME', 'no indicado')}",
            f"OCR: {'Tesseract, idiomas ' + ocr.idiomas() if self.opciones.ocr_disponible else 'no disponible'}"
            f" · Resolución {self.opciones.dpi} ppp",
            "",
            "DATOS REEMPLAZADOS POR TIPO (sin valores originales)",
        ]
        por_tipo: dict[str, list] = {}
        for e in activas:
            por_tipo.setdefault(e.nombre_tipo, []).append(e)
        for tipo, ents in por_tipo.items():
            lineas.append(f"  {tipo}: {len(ents)} distinto(s), {sum(e.conteo for e in ents)} reemplazo(s)")
        descartadas = [e for e in self.registro.entidades if not e.activo]
        lineas += [f"  Detecciones descartadas en la revisión humana: {len(descartadas)}", "", "ARCHIVOS"]
        for r in self.resultados:
            lineas.append(f"- {r.origen.name}")
            for s in r.salidas:
                lineas.append(f"    Resultado: {s.name}")
            lineas.append(f"    Reemplazos: {r.reemplazos} · Datos detectados que quedaron en la salida: {r.residuos}")
            if r.rostros or r.firmas:
                lineas.append(f"    Rostros tapados: {r.rostros} · Firmas o sellos tapados: {r.firmas}")
            for nombre, codigo in r.huellas.items():
                lineas.append(f"    SHA-256 {nombre}: {codigo}")
            if r.paginas:
                lineas.append(f"    Páginas: {r.paginas} · con texto buscable (OCR o digital): {r.paginas_con_texto}"
                              f" · en blanco: {r.paginas_en_blanco} · cobertura: {r.cobertura_ocr:.0f} %")
            lineas += [f"    Aviso: {a}" for a in r.avisos]
        for ruta, msg in self.errores.items():
            lineas.append(f"- {ruta.name}\n    NO PROCESADO: {msg}")
        lineas += ["", "La huella SHA-256 identifica cada archivo: si alguien cambia un solo carácter, la huella cambia.",
                   "Para comprobarla en Windows: certutil -hashfile <archivo> SHA256",
                   "", "Las etiquetas son consistentes en todos los archivos del lote: la misma persona o dato",
                   "conserva la misma etiqueta. La revisión final del resultado corresponde a quien firma."]
        if guardar_clave:
            lineas.append("Se generó una tabla de correspondencias: con ella el resultado es reversible "
                          "(seudonimización). Guárdela por separado y con acceso restringido.")
        (carpeta / f"Bitacora_{sello}.txt").write_text("\n".join(lineas), encoding="utf-8-sig")
        if guardar_clave:
            with open(carpeta / f"CLAVE_REVERSIBLE_{sello}.csv", "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Etiqueta", "Tipo", "Valor original", "Variantes reconocidas"])
                for e in activas:
                    w.writerow([e.etiqueta, e.nombre_tipo, e.valor, " | ".join(sorted(e.variantes | e.sueltas))])


def huella(ruta: Path) -> str:
    """SHA-256 del archivo, leído por partes."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1024 * 1024), b""):
            h.update(trozo)
    return h.hexdigest()


def _nombre_seguro(texto: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", texto).strip(" .") or "documento"


def _nombre_libre(carpeta: Path, base: str, ext: str) -> Path:
    candidato = carpeta / f"{base}{ext}"
    n = 2
    while candidato.exists():
        candidato = carpeta / f"{base}_{n}{ext}"
        n += 1
    return candidato


# ------------------------------------------------------------- preferencias
def ruta_config() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home() / ".config")
    return base / "AnonimizadorJuridico" / "config.json"


def cargar_config() -> dict:
    defecto = {"tam_letra": 20, "estilo": "etiqueta", "dpi": 300, "excluidos": [], "pdf_de_imagenes": True,
               "word_editable": False, "nivel": "interno", "idioma": "es"}
    ruta = ruta_config()
    if ruta.is_file():
        try:
            defecto.update(json.loads(ruta.read_text(encoding="utf-8")))
        except (ValueError, OSError) as exc:
            log.warning("No se pudo leer la configuración (%s); se usan valores por defecto.", exc)
    return defecto


def guardar_config(cfg: dict) -> None:
    ruta = ruta_config()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def nombres_tipos() -> dict[str, str]:
    return dict(TIPOS)
