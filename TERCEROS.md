# Componentes de terceros

Anonimizador Jurídico se publica con licencia MIT (archivo `LICENSE`). La carpeta portátil incluye los componentes de abajo, todos de código abierto salvo las bibliotecas de sistema de Microsoft Visual C++, y sin modificar salvo donde se indica. Cada uno conserva su propia licencia. Los textos completos viajan en la carpeta: junto a cada componente (`runtime\LICENSE.txt`, `tesseract\LICENSE`, las carpetas `*.dist-info` de cada biblioteca) y en `licencias\` para los modelos y las bibliotecas de Microsoft.

## Programa y bibliotecas de Python

| Componente | Versión | Licencia | Dónde queda |
|---|---|---|---|
| CPython (compilación de python-build-standalone) | 3.12.16 | PSF-2.0 | `runtime\` |
| pypdfium2 y PDFium | 5.15.2 | Apache-2.0 o BSD-3-Clause; PDFium: BSD-3-Clause | `runtime\Lib\site-packages\pypdfium2*` |
| ReportLab | 5.1.3 | BSD-3-Clause | `runtime\Lib\site-packages\reportlab` |
| charset-normalizer | 3.5.3 | MIT | `runtime\Lib\site-packages\charset_normalizer` |
| ONNX Runtime | 1.32.0 | MIT | `runtime\Lib\site-packages\onnxruntime` |
| NumPy | 2.5.5 | BSD-3-Clause (con partes 0BSD, MIT, Zlib y CC0-1.0) | `runtime\Lib\site-packages\numpy` |
| Pillow | 13.0.0 | MIT-CMU | `runtime\Lib\site-packages\PIL` |
| lxml | 6.2.1 | BSD-3-Clause | `runtime\Lib\site-packages\lxml` |
| python-docx | 1.2.0 | MIT | `runtime\Lib\site-packages\docx` |
| pytesseract | 0.3.13 | Apache-2.0 | `runtime\Lib\site-packages\pytesseract` |
| striprtf | 0.0.35 | BSD-3-Clause | `runtime\Lib\site-packages\striprtf` |
| packaging | 26.4 | Apache-2.0 o BSD-2-Clause | `runtime\Lib\site-packages\packaging` |
| typing_extensions | 4.16.0 | PSF-2.0 | `runtime\Lib\site-packages\typing_extensions.py` |

CPython trae a su vez OpenSSL (Apache-2.0), libffi (MIT), SQLite (dominio público), zlib (Zlib), bzip2, XZ, mpdecimal y Tcl/Tk, cada uno con su licencia en `runtime\LICENSE.txt`.

## OCR

| Componente | Versión | Licencia | Dónde queda |
|---|---|---|---|
| Tesseract OCR (compilación para Windows de la Universitätsbibliothek Mannheim) | 5.4.0.20240606 | Apache-2.0 | `tesseract\` |
| Modelos tessdata_fast: español, inglés, francés y orientación | 4.1.0 | Apache-2.0 | `tessdata\` |

Tesseract usa Leptonica (licencia tipo BSD) y las bibliotecas de imagen y compresión de su compilación: libtiff, libpng, libjpeg-turbo, libwebp, OpenJPEG, giflib, LERC, libdeflate, zstd, LZ4, XZ, bzip2, zlib, libarchive, libb2, expat, libiconv (LGPL-2.1), JBIG-KIT (GPL-2.0), OpenSSL y las bibliotecas de ejecución de GCC (GPL-3.0 con la excepción de biblioteca de ejecución de GCC). Se distribuyen como archivos DLL separados, sin cambios.

## Modelos, letras y bibliotecas de sistema

| Componente | Licencia | Nota |
|---|---|---|
| Detector de rostros YuNet 2023mar (OpenCV Zoo) | MIT | Único cambio: la entrada del modelo admite cualquier tamaño de imagen (se quitó el tamaño fijo 640 × 640 de la declaración de entrada). Los pesos son los originales |
| Letra Epilogue (Etcetera Type Co., empaquetada por Fontsource) | SIL Open Font License 1.1 | `app\ui\fuentes\LICENCIA-Epilogue-OFL.txt` |
| Bibliotecas de ejecución de Microsoft Visual C++ (`vcruntime140.dll`, `vcruntime140_1.dll`, `msvcp140.dll`, `msvcp140_1.dll`) | Bibliotecas de sistema redistribuibles de Microsoft | Las dos primeras vienen con CPython; las otras dos se toman del paquete msvc-runtime 14.51.36231 de PyPI. Son bibliotecas de sistema en el sentido de la sección 1 de la GPL v3 |

## Sin código propietario

El proyecto no usa componentes con licencia doble comercial ni código cerrado. El motor de PDF es PDFium con ReportLab, y la detección de rostros corre en ONNX Runtime, justamente para evitar dependencias con licencia comercial.
