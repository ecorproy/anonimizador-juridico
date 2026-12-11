"""Uso sin ventana: python -m anonimizador archivo1 archivo2 ... [--salida carpeta] [--estilo iniciales] [--clave]
Acepta todas las detecciones sin revisión; para revisar una por una, use la aplicación con ventana."""
import argparse
import logging
from pathlib import Path

from .detector import Registro, cargar_nlp
from .formatos.base import Opciones
from .motor import Lote, cargar_config


def main() -> int:
    p = argparse.ArgumentParser(prog="anonimizador")
    p.add_argument("archivos", nargs="+", type=Path)
    p.add_argument("--salida", type=Path)
    p.add_argument("--estilo", choices=["etiqueta", "iniciales", "letras"], default="etiqueta")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--clave", action="store_true", help="genera la tabla de correspondencias (reversible)")
    p.add_argument("--listar", action="store_true", help="muestra lo detectado")
    p.add_argument("--profunda", action="store_true", help="búsqueda profunda (guía ABC, identificación indirecta)")
    p.add_argument("--word", action="store_true", help="PDF escaneados e imágenes: también un Word editable")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    cfg = cargar_config()
    lote = Lote(a.archivos, Opciones(dpi=a.dpi, word_editable=a.word, progreso=lambda m, _f=None: print(m)),
                Registro(a.estilo, set(cfg["excluidos"])))
    lote.analizar(cargar_nlp())
    if a.profunda:
        lote.profundizar()
    if a.listar:
        for e in lote.registro.entidades:
            print(f"{e.etiqueta:22} {e.nombre_tipo:14} {e.valor}")
    carpeta = lote.anonimizar(a.salida, a.clave)
    for r in lote.resultados:
        cob = f" · OCR {r.cobertura_ocr:.0f} %" if r.paginas else ""
        vis = f" · rostros {r.rostros} · firmas o sellos {r.firmas}" if r.rostros or r.firmas else ""
        print(f"{r.origen.name}: {r.reemplazos} reemplazos · residuos {r.residuos}{cob}{vis} → {', '.join(s.name for s in r.salidas)}")
        for av in r.avisos:
            print("   aviso:", av)
    for ruta, msg in lote.errores.items():
        print(f"{ruta.name}: ERROR {msg}")
    print("Carpeta:", carpeta)
    return 1 if lote.errores else 0


if __name__ == "__main__":
    raise SystemExit(main())
