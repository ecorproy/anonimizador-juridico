"""Anonimizador Jurídico: servidor local (solo 127.0.0.1) y ventana propia en Edge.

Nada sale de la computadora: la interfaz es una página servida desde este mismo programa y los
documentos se procesan aquí. Cada llamada exige una ficha aleatoria creada al arrancar, para que
ninguna otra página abierta en el navegador pueda usar el programa.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from anonimizador import ocr
from anonimizador.detector import TIPOS, Registro, cargar_nlp, normalizar
from anonimizador.formatos.base import Cancelado, ErrorFormato, Opciones
from anonimizador.motor import EXTENSIONES, VERSION, Lote, cargar_config, guardar_config
from anonimizador.mensajes import traducir, traducir_guia
from anonimizador.profunda import guia
from anonimizador.restaurar import restaurar_archivo, restaurar_texto, tabla_de_csv, tabla_de_registro

BASE = Path(__file__).resolve().parent
UI = BASE / "ui"
# Marca propia opcional: una carpeta «marca» junto a Anonimizador.exe con logo.png, favicon.ico y firma.json.
# Reemplaza la marca neutra sin tocar el ejecutable firmado.
MARCA = next((c for c in (BASE.parent / "marca", BASE / "marca") if c.is_dir()), None)
ARCHIVOS_MARCA = {"/marca.png": "logo.png", "/favicon.ico": "favicon.ico", "/marca.json": "firma.json"}
DATOS = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or Path.home()) / "AnonimizadorJuridico"
FICHA = secrets.token_urlsafe(24)
LATIDO_MAX = 25  # segundos sin noticias de la ventana antes de cerrar
log = logging.getLogger("servidor")

DIALOGO = r"""
import json, sys, tkinter as tk
from tkinter import filedialog
r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)
if sys.argv[1] == 'carpeta':
    c = filedialog.askdirectory(parent=r, title='Elija la carpeta del caso'); res = [c] if c else []
else:
    res = list(filedialog.askopenfilenames(parent=r, title='Elija los documentos',
          filetypes=[('Documentos admitidos', sys.argv[2]), ('Todos', '*.*')]))
print(json.dumps(res))
"""


class Estado:
    """Lo que la ventana está haciendo ahora. Un solo usuario, una sola ventana a la vez."""

    def __init__(self):
        self.cfg = cargar_config()
        self.archivos: list[Path] = []
        self.lote: Lote | None = None
        self.registro: Registro | None = None
        self.ocupado = False
        self.mensaje = ""
        self.fase = "inicio"  # inicio · analizando · revision · anonimizando · terminado · error
        self.error = ""
        self.resumen: dict | None = None
        self.cancelar = threading.Event()
        self.ultimo_latido = time.time()
        self.temporal = Path(tempfile.mkdtemp(prefix="anonimizador_"))
        self.nlp = None
        self.ocr_ok: bool | None = None
        self.cerrojo = threading.Lock()
        self.fraccion: float | None = None
        self.inicio = time.time()
        self.profunda_hecha = False
        self.aviso = ""
        self.tabla_cargada: dict[str, str] | None = None  # clave CSV cargada para restaurar respuestas de IA

    # ---------------------------------------------------------------- archivos
    def sumar(self, rutas):
        for r in rutas:
            p = Path(r)
            if p.is_dir():
                self.sumar(sorted(x for x in p.rglob("*") if x.suffix.lower() in EXTENSIONES
                                  and "Anonimizados" not in x.parts))
            elif p.is_file() and p not in self.archivos:
                self.archivos.append(p)
        self.invalidar()

    def invalidar(self):
        self.lote, self.registro, self.resumen = None, None, None
        self.fase = "inicio"
        self.profunda_hecha, self.aviso = False, ""

    def lista_archivos(self):
        return [{"nombre": p.name, "carpeta": "arrastrado a la ventana" if self.temporal in p.parents else str(p.parent),
                 "tipo": p.suffix.lower().lstrip(".").upper(), "kb": max(1, p.stat().st_size // 1024) if p.exists() else 0}
                for p in self.archivos]

    def datos(self):
        if not self.registro:
            return []
        orden = list(TIPOS)
        ents = sorted(self.registro.entidades, key=lambda e: (orden.index(e.tipo), self.registro.entidades.index(e)))
        return [{"id": self.registro.entidades.index(e), "tipo": e.nombre_tipo, "clave": e.tipo, "valor": e.valor,
                 "etiqueta": e.etiqueta, "activo": e.activo, "manual": e.manual, "dudoso": e.dudoso} for e in ents]

    def aplicar_nivel(self, nivel: str):
        """Uso interno: solo datos directos. Publicar o enviar a IA: búsqueda profunda completa."""
        self.cfg["nivel"] = nivel
        guardar_config(self.cfg)
        if not self.registro:
            return
        if nivel == "interno":
            for e in self.registro.entidades:
                if e.dudoso:
                    self.registro.activar(e, False)
            self.registro.tachar_imagenes = False
        elif not self.profunda_hecha:
            self.profundizar()
        else:
            for e in self.registro.entidades:
                if e.dudoso:
                    self.registro.activar(e, True)
            self.registro.tachar_imagenes = True

    def tabla_restaurar(self) -> dict[str, str]:
        return self.tabla_cargada or (tabla_de_registro(self.registro) if self.registro else {})

    def profundizar(self):
        def trabajo():
            self.mensaje = "Búsqueda profunda"
            nuevos = self.lote.profundizar()
            self.profunda_hecha = True
            self.mensaje = ""
            self.fase = "revision"
            self.aviso = (f"La búsqueda profunda agregó {nuevos} dato(s) marcados como posibles. Revíselos."
                          if nuevos else "La búsqueda profunda no encontró datos nuevos.")
        return self._correr("profundizando", trabajo)

    # ---------------------------------------------------------------- trabajos
    def _opciones(self):
        return Opciones(dpi=int(self.cfg.get("dpi", 300)), pdf_de_imagenes=bool(self.cfg.get("pdf_de_imagenes", True)),
                        word_editable=bool(self.cfg.get("word_editable", False)),
                        progreso=self._progreso, cancelado=self.cancelar.is_set)

    def _progreso(self, m, fraccion=None):
        self.mensaje = m
        if fraccion is not None:
            self.fraccion = max(self.fraccion or 0.0, min(1.0, fraccion))

    def restante(self) -> int | None:
        """Segundos que faltan, estimados por el avance; None mientras no haya base suficiente."""
        f = self.fraccion or 0.0
        transcurrido = time.time() - self.inicio
        if f < 0.03 or transcurrido < 8:
            return None
        return int(transcurrido * (1 - f) / f)

    def _correr(self, fase, trabajo):
        with self.cerrojo:
            if self.ocupado:
                return False
            self.ocupado, self.fase, self.error, self.aviso = True, fase, "", ""
            self.fraccion, self.inicio = None, time.time()
            self.cancelar.clear()

        def envoltura():
            try:
                trabajo()
            except Cancelado as exc:
                self.fase = "revision" if fase in ("anonimizando", "profundizando") else "inicio"
                if fase == "analizando":
                    self.lote = self.registro = None
                self.error = str(exc)
            except ErrorFormato as exc:
                self.fase, self.error = "error", str(exc)
            except Exception as exc:  # se registra y se muestra en la ventana
                log.exception("Fallo en %s", fase)
                self.fase, self.error = "error", f"Ocurrió un problema inesperado: {exc}"
            finally:
                self.ocupado = False

        threading.Thread(target=envoltura, daemon=True).start()
        return True

    def analizar(self):
        def trabajo():
            if self.nlp is None:
                self.mensaje = "Preparando el reconocedor de nombres"
                self.nlp = cargar_nlp() or False
            lote = Lote(list(self.archivos), self._opciones(),
                        Registro(self.cfg.get("estilo", "etiqueta"), set(self.cfg.get("excluidos", [])),
                                 self.cfg.get("idioma", "es")))
            lote.analizar(self.nlp or None)
            if self.cfg.get("nivel", "interno") != "interno":
                lote.profundizar()
                self.profunda_hecha = True
            self.lote, self.registro = lote, lote.registro
            avisos = [f"{r.name}: {m}" for r, m in lote.errores.items()]
            avisos += [f"{a.ruta.name}: {x}" for a in lote.analisis.values() for x in a.avisos]
            self.resumen = {"avisos": avisos}
            self.mensaje = ""
            self.fase = "revision"
        return self._correr("analizando", trabajo)

    def anonimizar(self, clave: bool):
        def trabajo():
            self.lote.opciones = self._opciones()
            carpeta = self.lote.anonimizar(DATOS_SALIDA() if self._hay_arrastrados() else None, clave)
            res = self.lote.resultados
            self.resumen = {
                "carpeta": str(carpeta),
                "documentos": [{"origen": r.origen.name, "salidas": [s.name for s in r.salidas],
                                "reemplazos": r.reemplazos, "residuos": r.residuos, "paginas": r.paginas,
                                "rostros": r.rostros, "firmas": r.firmas,
                                "con_texto": r.paginas_con_texto, "en_blanco": r.paginas_en_blanco,
                                "cobertura": None if r.cobertura_ocr is None else round(r.cobertura_ocr),
                                "avisos": r.avisos} for r in res],
                "errores": [f"{p.name}: {m}" for p, m in self.lote.errores.items()],
                "clave": clave,
            }
            self.mensaje = ""
            self.fase = "terminado"
        return self._correr("anonimizando", trabajo)

    def _hay_arrastrados(self):
        return any(self.temporal in p.parents for p in self.archivos)


def DATOS_SALIDA() -> Path:
    docs = Path(os.environ.get("USERPROFILE") or Path.home()) / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "Anonimizados" / time.strftime("%Y-%m-%d_%H%M%S")


EST = Estado()


def elegir(tipo: str) -> list[str]:
    patron = " ".join("*" + e for e in EXTENSIONES)
    exe = sys.executable
    r = subprocess.run([exe, "-c", DIALOGO, tipo, patron], capture_output=True, text=True, timeout=3600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        log.warning("El diálogo de archivos falló: %s", r.stderr[-400:])
        return []
    return json.loads(r.stdout.strip() or "[]")


def abrir_carpeta(ruta: str, archivo: Path | None = None) -> bool:
    """Abre el Explorador en la carpeta de resultados, con el primer resultado seleccionado, y lo trae al frente.

    Windows no deja que un programa en segundo plano ponga su ventana delante de la que se está usando:
    por eso el Explorador se abría detrás de la ventana del Anonimizador y parecía que no hacía nada."""
    try:
        if sys.platform == "win32":
            if archivo is not None and archivo.exists():
                subprocess.Popen(["explorer.exe", "/select,", str(archivo)])
            else:
                subprocess.Popen(["explorer.exe", str(ruta)])
            threading.Thread(target=_al_frente, args=(Path(ruta).name,), daemon=True).start()
        else:
            subprocess.Popen(["xdg-open", ruta])
    except OSError as exc:
        log.error("No se pudo abrir la carpeta %s: %s", ruta, exc)
        return False
    return True


def _al_frente(nombre_carpeta: str):
    """Busca la ventana del Explorador recién abierta y la pone delante (truco de la tecla Alt de Windows)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    encontrada = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def revisar(hwnd, _):
        clase = ctypes.create_unicode_buffer(64)
        titulo = ctypes.create_unicode_buffer(512)
        user32.GetClassNameW(hwnd, clase, 64)
        user32.GetWindowTextW(hwnd, titulo, 512)
        if clase.value == "CabinetWClass" and nombre_carpeta.lower() in titulo.value.lower() and user32.IsWindowVisible(hwnd):
            encontrada.append(hwnd)
            return False
        return True

    for _ in range(40):
        user32.EnumWindows(PROC(revisar), 0)
        if encontrada:
            hwnd = encontrada[0]
            user32.keybd_event(0x12, 0, 0, 0)        # Alt abajo
            user32.keybd_event(0x12, 0, 0x0002, 0)   # Alt arriba
            user32.ShowWindow(hwnd, 9)               # restaurar
            user32.SetForegroundWindow(hwnd)
            return
        time.sleep(0.15)


class Manejador(BaseHTTPRequestHandler):
    server_version = "Anonimizador"

    def log_message(self, formato, *args):
        log.debug(formato, *args)

    # ---------------------------------------------------------------- respuestas
    def _json(self, datos, codigo=200):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _archivo(self, ruta: Path, raiz: Path = UI):
        if not ruta.is_file() or raiz not in ruta.resolve().parents:
            self.send_error(404)
            return
        datos = ruta.read_bytes()
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        if ruta.suffix == ".woff2":
            tipo = "font/woff2"
        self.send_response(200)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if tipo.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                                                    "script-src 'self'; connect-src 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(datos)

    def _autorizado(self) -> bool:
        consulta = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        # las imágenes de vista previa no pueden mandar cabeceras: llevan la ficha en la dirección
        if self.headers.get("X-Ficha") != FICHA and consulta.get("t", [""])[0] != FICHA:
            self._json({"error": "no autorizado"}, 403)
            return False
        EST.ultimo_latido = time.time()
        return True

    def _cuerpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    # ---------------------------------------------------------------- rutas
    def do_GET(self):
        ruta = urllib.parse.urlparse(self.path).path
        if ruta in ("/", "/index.html"):
            return self._archivo(UI / "index.html")
        if ruta in ARCHIVOS_MARCA:
            propio = MARCA / ARCHIVOS_MARCA[ruta] if MARCA else None
            if propio and propio.is_file():
                return self._archivo(propio, MARCA)
            if ruta == "/marca.json":
                return self._json({})
        if not ruta.startswith("/api/"):
            return self._archivo((UI / ruta.lstrip("/")).resolve())
        if not self._autorizado():
            return None
        consulta = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if ruta == "/api/contexto" and EST.lote:
            ent = EST.registro.entidades[int(consulta["id"][0])]
            return self._json({"ocurrencias": EST.lote.ocurrencias(ent)})
        if ruta == "/api/vista" and EST.lote:
            ent = EST.registro.entidades[int(consulta["id"][0])]
            png = EST.lote.vista(ent, int(consulta["i"][0]), int(consulta["p"][0]))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(png)))
            self.end_headers()
            self.wfile.write(png)
            return None
        if ruta == "/api/estado":
            if EST.ocr_ok is None:
                EST.ocr_ok = ocr.disponible()
            idioma = EST.cfg.get("idioma", "es")
            resumen = EST.resumen
            if resumen and idioma != "es":
                resumen = json.loads(json.dumps(resumen))
                resumen["avisos"] = [traducir(a, idioma) for a in resumen.get("avisos", [])]
                for d in resumen.get("documentos", []):
                    d["avisos"] = [traducir(a, idioma) for a in d["avisos"]]
            return self._json({"version": VERSION, "ocr": EST.ocr_ok, "idiomas": ocr.idiomas(), "fase": EST.fase,
                               "ocupado": EST.ocupado, "idioma": idioma, "nivel": EST.cfg.get("nivel", "interno"),
                               "word_editable": EST.cfg.get("word_editable", False),
                               "excluidos": EST.cfg.get("excluidos", []), "tabla": bool(EST.tabla_restaurar()),
                               "tabla_cargada": EST.tabla_cargada is not None,
                               "mensaje": traducir(EST.mensaje, idioma), "error": traducir(EST.error, idioma),
                               "resumen": resumen,
                               "fraccion": EST.fraccion if EST.ocupado else None,
                               "restante": EST.restante() if EST.ocupado else None,
                               "archivos": EST.lista_archivos(), "datos": EST.datos(),
                               "tam_letra": EST.cfg.get("tam_letra", 20), "estilo": EST.cfg.get("estilo", "etiqueta"),
                               "pdf_de_imagenes": EST.cfg.get("pdf_de_imagenes", True),
                               "tipos": [{"clave": k, "nombre": v} for k, v in TIPOS.items()],
                               "guia": traducir_guia(guia(EST.registro), idioma) if EST.registro else [],
                               "profunda": EST.profunda_hecha, "aviso": traducir(EST.aviso, idioma),
                               "tachar_imagenes": bool(EST.registro and EST.registro.tachar_imagenes),
                               "extensiones": EXTENSIONES})
        return self._json({"error": "ruta desconocida"}, 404)

    def do_POST(self):
        ruta = urllib.parse.urlparse(self.path).path
        if not self._autorizado():
            return None
        if ruta == "/api/clave":
            try:
                EST.tabla_cargada = tabla_de_csv(self._cuerpo())
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            return self._json({"ok": True, "datos": len(EST.tabla_cargada)})
        if ruta == "/api/restaurar_archivo":
            nombre = Path(urllib.parse.unquote(self.headers.get("X-Nombre", "respuesta.txt"))).name
            carpeta = Path(tempfile.mkdtemp(dir=EST.temporal))
            origen = carpeta / nombre
            origen.write_bytes(self._cuerpo())
            salida = DATOS_SALIDA().parent / "Restaurados"
            salida.mkdir(parents=True, exist_ok=True)
            destino = salida / (origen.stem + "_RESTAURADO" + origen.suffix)
            try:
                cambios = restaurar_archivo(origen, destino, EST.tabla_restaurar())
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            EST.carpeta_restaurados = destino
            return self._json({"ok": True, "ruta": str(destino), "cambios": cambios})
        if ruta == "/api/subir":
            nombre = Path(urllib.parse.unquote(self.headers.get("X-Nombre", "documento"))).name
            if Path(nombre).suffix.lower() not in EXTENSIONES:
                return self._json({"error": f"{nombre}: formato no admitido"}, 400)
            carpeta = Path(tempfile.mkdtemp(dir=EST.temporal))
            destino = carpeta / nombre
            pendiente = int(self.headers.get("Content-Length") or 0)
            with open(destino, "wb") as f:  # por partes: un archivo de 400 MB no pasa entero por la memoria
                while pendiente > 0:
                    trozo = self.rfile.read(min(pendiente, 1024 * 1024))
                    if not trozo:
                        break
                    f.write(trozo)
                    pendiente -= len(trozo)
            if pendiente:
                destino.unlink(missing_ok=True)
                return self._json({"error": f"{nombre}: la copia quedó incompleta. Vuelva a arrastrarlo."}, 400)
            EST.sumar([destino])
            return self._json({"ok": True})
        datos = json.loads(self._cuerpo() or b"{}")
        if ruta == "/api/latido":
            return self._json({"ok": True})
        if ruta == "/api/restaurar":
            texto, cambios = restaurar_texto(str(datos.get("texto", "")), EST.tabla_restaurar())
            return self._json({"texto": texto, "cambios": cambios})
        if EST.ocupado and ruta not in ("/api/cancelar", "/api/preferencias", "/api/idioma"):
            return self._json({"error": "Hay un trabajo en curso."}, 409)
        if ruta == "/api/elegir":
            EST.sumar(elegir("carpeta" if datos.get("tipo") == "carpeta" else "archivos"))
        elif ruta == "/api/quitar":
            i = int(datos.get("indice", -1))
            if 0 <= i < len(EST.archivos):
                del EST.archivos[i]
                EST.invalidar()
        elif ruta == "/api/vaciar":
            EST.archivos.clear()
            EST.invalidar()
        elif ruta == "/api/analizar":
            if not EST.archivos:
                return self._json({"error": "Agregue al menos un documento."}, 400)
            EST.analizar()
        elif ruta == "/api/marcar" and EST.registro:
            EST.registro.activar(EST.registro.entidades[int(datos["id"])], bool(datos["activo"]))
        elif ruta == "/api/agregar" and EST.registro:
            texto = str(datos.get("texto", "")).strip()
            if texto:
                EST.registro.agregar(str(datos.get("tipo", "PERSONA")), texto, manual=True)
                EST.registro.completar_variantes()
        elif ruta == "/api/excluir" and EST.registro:
            ent = EST.registro.entidades[int(datos["id"])]
            EST.cfg["excluidos"] = sorted(set(EST.cfg.get("excluidos", [])) | {normalizar(ent.valor)})
            EST.registro.activar(ent, False)
            guardar_config(EST.cfg)
        elif ruta == "/api/estilo":
            EST.cfg["estilo"] = datos.get("estilo", "etiqueta")
            guardar_config(EST.cfg)
            if EST.registro:
                EST.registro.cambiar_estilo(EST.cfg["estilo"], EST.cfg.get("idioma", "es"))
        elif ruta == "/api/nivel":
            EST.aplicar_nivel(datos.get("nivel", "interno"))
        elif ruta == "/api/idioma":
            EST.cfg["idioma"] = datos.get("idioma", "es") if datos.get("idioma") in ("es", "en", "fr") else "es"
            guardar_config(EST.cfg)
            if EST.registro:
                EST.registro.cambiar_estilo(EST.registro.estilo, EST.cfg["idioma"])
        elif ruta == "/api/excluidos_quitar":
            valor = normalizar(str(datos.get("valor", "")))
            EST.cfg["excluidos"] = [x for x in EST.cfg.get("excluidos", []) if x != valor]
            guardar_config(EST.cfg)
            if EST.registro:
                EST.registro.excluidos.discard(valor)
        elif ruta == "/api/excluidos_agregar":
            valor = normalizar(str(datos.get("valor", "")))
            if valor:
                EST.cfg["excluidos"] = sorted(set(EST.cfg.get("excluidos", [])) | {valor})
                guardar_config(EST.cfg)
        elif ruta == "/api/abrir_restaurados" and getattr(EST, "carpeta_restaurados", None):
            abrir_carpeta(str(EST.carpeta_restaurados.parent), EST.carpeta_restaurados)
        elif ruta == "/api/olvidar_clave":
            EST.tabla_cargada = None
        elif ruta == "/api/preferencias":
            if "word_editable" in datos:
                EST.cfg["word_editable"] = bool(datos["word_editable"])
            if "tam_letra" in datos:
                EST.cfg["tam_letra"] = max(14, min(36, int(datos["tam_letra"])))
            if "pdf_de_imagenes" in datos:
                EST.cfg["pdf_de_imagenes"] = bool(datos["pdf_de_imagenes"])
            guardar_config(EST.cfg)
        elif ruta == "/api/anonimizar":
            if not EST.lote:
                return self._json({"error": "Primero busque los datos personales."}, 400)
            EST.anonimizar(bool(datos.get("clave")))
        elif ruta == "/api/profunda":
            if not EST.lote:
                return self._json({"error": "Primero busque los datos personales."}, 400)
            EST.profundizar()
        elif ruta == "/api/imagenes" and EST.registro:
            EST.registro.tachar_imagenes = bool(datos.get("activo"))
        elif ruta == "/api/cancelar":
            EST.cancelar.set()
        elif ruta == "/api/abrir" and EST.resumen and EST.resumen.get("carpeta"):
            primera = next((d for d in EST.resumen["documentos"] if d["salidas"]), None)
            archivo = Path(EST.resumen["carpeta"]) / primera["salidas"][0] if primera else None
            if not abrir_carpeta(EST.resumen["carpeta"], archivo):
                return self._json({"error": "Windows no abrió la carpeta. Use «Copiar ruta» y péguela en el "
                                            "Explorador de archivos."}, 500)
        elif ruta == "/api/nuevo":
            EST.archivos.clear()
            EST.invalidar()
        else:
            return self._json({"error": "ruta desconocida"}, 404)
        return self._json({"ok": True})


# -------------------------------------------------------------------- arranque
def navegador_app(url: str) -> bool:
    """Abre la interfaz como ventana propia (sin barras de navegador) con Edge o Chrome."""
    candidatos = []
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        raiz = os.environ.get(var)
        if raiz:
            candidatos += [Path(raiz) / "Microsoft/Edge/Application/msedge.exe",
                           Path(raiz) / "Google/Chrome/Application/chrome.exe"]
    candidatos += [Path(p) for p in filter(None, (shutil.which("msedge"), shutil.which("google-chrome"),
                                                  shutil.which("chromium")))]
    perfil = DATOS / "ventana"
    for exe in candidatos:
        if exe.is_file():
            subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={perfil}", "--window-size=1366,900",
                              "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"])
            return True
    return webbrowser.open(url)


def ya_abierto() -> bool:
    """Si el programa ya está corriendo, abre otra ventana hacia él en vez de arrancar dos veces."""
    archivo = DATOS / "sesion.json"
    if not archivo.is_file():
        return False
    try:
        previa = json.loads(archivo.read_text(encoding="utf-8"))
        pedido = urllib.request.Request(f"http://127.0.0.1:{previa['puerto']}/api/latido", data=b"{}", method="POST",
                                        headers={"X-Ficha": previa["ficha"]})
        urllib.request.urlopen(pedido, timeout=2).read()
    except (OSError, ValueError, KeyError):
        return False
    navegador_app(f"http://127.0.0.1:{previa['puerto']}/#{previa['ficha']}")
    return True


def vigilar(servidor):
    while True:
        time.sleep(3)
        if not EST.ocupado and time.time() - EST.ultimo_latido > LATIDO_MAX:
            servidor.shutdown()
            return


def main():
    DATOS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATOS / "registro.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if ya_abierto():
        return
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    puerto = servidor.server_address[1]
    (DATOS / "sesion.json").write_text(json.dumps({"puerto": puerto, "ficha": FICHA}), encoding="utf-8")
    EST.ultimo_latido = time.time() + 30  # margen para que la ventana termine de abrir
    threading.Thread(target=vigilar, args=(servidor,), daemon=True).start()
    if "--sin-ventana" not in sys.argv:
        navegador_app(f"http://127.0.0.1:{puerto}/#{FICHA}")
    else:
        print(f"http://127.0.0.1:{puerto}/#{FICHA}", flush=True)
    try:
        servidor.serve_forever()
    finally:
        (DATOS / "sesion.json").unlink(missing_ok=True)
        shutil.rmtree(EST.temporal, ignore_errors=True)


if __name__ == "__main__":
    main()
