#!/bin/sh
# Descarga las piezas de terceros que lleva la carpeta portátil y comprueba la suma SHA-256 de cada una.
# Todas son de código abierto; la lista de licencias está en TERCEROS.md.
# Uso: sh descargar_piezas.sh [carpeta]   (por defecto /tmp/win, la que lee empaquetar.sh)
# Requiere: curl, 7z (p7zip-full), python3 con pip.
set -eu
PIEZAS=${1:-/tmp/win}
RAIZ=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$PIEZAS/ruedas" "$PIEZAS/tessdata"

bajar() {  # url destino sha256
    if [ ! -f "$2" ] || ! echo "$3  $2" | sha256sum -c --status; then
        curl -fsSL --retry 3 -o "$2" "$1"
    fi
    echo "$3  $2" | sha256sum -c --quiet
}

# CPython 3.12 para Windows, compilado por python-build-standalone (licencia PSF)
bajar "https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.12.16%2B20261026-x86_64-pc-windows-msvc-install_only.tar.gz" \
      "$PIEZAS/py.tgz" 590dfcbe3a34c07301e6332e13e2188b98655cd072b08afa45a7998dc4c22bc5

# Tesseract OCR 5.4.0 para Windows, compilación de la UB Mannheim (Apache 2.0)
bajar "https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe" \
      "$PIEZAS/tess.exe" c885fff6998e0608ba4bb8ab51436e1c6775c2bafc2559a19b423e18678b60c9
rm -rf "$PIEZAS/tess" && 7z x -y -bd -o"$PIEZAS/tess" "$PIEZAS/tess.exe" > /dev/null

# Modelos de idioma tessdata_fast 4.1.0 (Apache 2.0)
TD=https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0
bajar "$TD/spa.traineddata" "$PIEZAS/tessdata/spa.traineddata" 6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464
bajar "$TD/eng.traineddata" "$PIEZAS/tessdata/eng.traineddata" 7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2
bajar "$TD/fra.traineddata" "$PIEZAS/tessdata/fra.traineddata" ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca
bajar "$TD/osd.traineddata" "$PIEZAS/tessdata/osd.traineddata" 9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff

# Ruedas de Python para Windows, desde PyPI, cada una con su suma en requirements-windows.txt
rm -f "$PIEZAS"/ruedas/*.whl
python3 -m pip download --quiet --dest "$PIEZAS/ruedas" --only-binary=:all: --platform win_amd64 \
    --python-version 3.12 --implementation cp --no-deps --require-hashes -r "$RAIZ/requirements-windows.txt"
echo "Piezas listas en $PIEZAS"
