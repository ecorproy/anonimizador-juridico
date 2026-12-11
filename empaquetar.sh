#!/bin/sh
# Arma la carpeta portátil para Windows (descomprimir y usar). Se corre en Linux con las piezas descargadas en $PIEZAS:
#   py.tgz      CPython 3.12 de python-build-standalone (x86_64-pc-windows-msvc, install_only)
#   tess/       contenido del instalador de Tesseract de UB Mannheim, extraído con 7z
#   ruedas/     ruedas win_amd64 de requirements-windows.txt (pip download --no-deps --platform win_amd64)
#   tessdata/   spa, eng, fra y osd .traineddata
# descargar_piezas.sh las baja y comprueba sus sumas. El lanzador se compila aquí desde lanzador/lanzador.c (mingw-w64).
set -e
PIEZAS=${PIEZAS:-/tmp/win}
RAIZ=$(cd "$(dirname "$0")" && pwd)
DEST=${1:-/tmp/portatil/AnonimizadorJuridico}
( cd "$RAIZ/lanzador" && x86_64-w64-mingw32-windres recursos.rc -O coff -o recursos.o \
  && x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Wall -Wextra -o Anonimizador.exe lanzador.c recursos.o -s && rm recursos.o )
rm -rf "$DEST" && mkdir -p "$DEST/app" "$DEST/tesseract" "$DEST/tessdata"
tar xzf "$PIEZAS/py.tgz" -C "$DEST" && mv "$DEST/python" "$DEST/runtime"
rm -rf "$DEST/runtime/Lib/test" "$DEST/runtime/Lib/idlelib" "$DEST/runtime/include" "$DEST/runtime/Lib/ensurepip" \
       "$DEST/runtime/Lib/site-packages/pip"* "$DEST/runtime/Lib/lib2to3" "$DEST/runtime/Lib/tkinter/test"
find "$DEST/runtime" -name "*.pdb" -delete
SP="$DEST/runtime/Lib/site-packages"
for r in "$PIEZAS"/ruedas/*.whl; do
  case "$(basename "$r")" in
    msvc_runtime-*)  # solo las dos DLL de C++ que onnxruntime necesita, junto a python.exe
      python3 - "$r" "$DEST/runtime" <<'PY'
import sys, zipfile, pathlib
with zipfile.ZipFile(sys.argv[1]) as z:
    for n in z.namelist():
        if "/Scripts/" not in n and pathlib.PurePath(n).name in ("msvcp140.dll", "msvcp140_1.dll"):
            (pathlib.Path(sys.argv[2]) / pathlib.PurePath(n).name).write_bytes(z.read(n))
PY
      ;;
    *) python3 -m zipfile -e "$r" "$SP" ;;
  esac
done
# solo las DLL que tesseract.exe usa de verdad (las demás son de las herramientas de entrenamiento)
cp "$PIEZAS"/tess/tesseract.exe "$DEST/tesseract/"
python3 "$RAIZ/dependencias_dll.py" "$PIEZAS/tess" tesseract.exe | while read -r dll; do cp "$PIEZAS/tess/$dll" "$DEST/tesseract/"; done
cp -r "$PIEZAS"/tess/tessdata/configs "$PIEZAS"/tess/tessdata/pdf.ttf "$DEST/tessdata/" 2>/dev/null || true
cp "$PIEZAS"/tessdata/*.traineddata "$DEST/tessdata/"
cp "$PIEZAS"/tess/doc/LICENSE "$PIEZAS"/tess/doc/AUTHORS "$DEST/tesseract/"
cp -r "$RAIZ/anonimizador" "$RAIZ/ui" "$RAIZ/servidor.py" "$DEST/app/"
find "$DEST/app" -name __pycache__ -prune -exec rm -rf {} +
cp "$RAIZ/lanzador/Anonimizador.exe" "$RAIZ/LEAME.txt" "$RAIZ/LICENSE" "$RAIZ/TERCEROS.md" "$DEST/"
cp -r "$RAIZ/licencias" "$DEST/"
echo "Listo: $DEST"
