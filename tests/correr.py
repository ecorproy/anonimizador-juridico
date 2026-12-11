"""Corre las pruebas sin pytest (así la compilación en GitHub Actions no instala nada más).
Uso: python3 tests/correr.py"""
import importlib.util
import sys
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent))
fallas = total = 0
for archivo in sorted(RAIZ.glob("test_*.py")):
    spec = importlib.util.spec_from_file_location(archivo.stem, archivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    for nombre, prueba in vars(modulo).items():
        if nombre.startswith("test_") and callable(prueba):
            total += 1
            try:
                prueba()
            except Exception:  # se informa y se cuenta; el resultado final sale con 1
                fallas += 1
                print(f"FALLA {archivo.name}::{nombre}")
                traceback.print_exc()
print(f"{total - fallas} de {total} pruebas pasan")
sys.exit(1 if fallas or not total else 0)
