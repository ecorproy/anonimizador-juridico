# Code signing policy · Política de firma de código

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

La firma de código de Anonimizador Jurídico es gratuita: la provee SignPath.io y el certificado lo emite SignPath Foundation.

## Qué se firma

Solo `Anonimizador.exe`, el lanzador compilado desde `lanzador/lanzador.c` en este repositorio. Los componentes de terceros (Python, Tesseract, bibliotecas) se incluyen tal como los publican sus autores y no se firman con este certificado; están listados en [TERCEROS.md](TERCEROS.md).

Cada versión firmada se compila en GitHub Actions desde el código de este repositorio con el flujo [`.github/workflows/compilar.yml`](.github/workflows/compilar.yml). Las piezas de terceros se descargan de sus fuentes oficiales y se comprueban por su suma SHA-256 ([`descargar_piezas.sh`](descargar_piezas.sh), [`requirements-windows.txt`](requirements-windows.txt)). Ninguna firma se emite sin la aprobación manual de un aprobador.

## Equipo y roles

| Rol | Qué hace | Personas |
|---|---|---|
| Autores (committers) | Pueden cambiar el código sin revisión adicional | Edward Cortés García ([ecorproy](https://github.com/ecorproy)) |
| Revisores | Revisan todo cambio que venga de fuera del equipo (pull requests) | Edward Cortés García ([ecorproy](https://github.com/ecorproy)) |
| Aprobadores | Aprueban cada solicitud de firma | Edward Cortés García ([ecorproy](https://github.com/ecorproy)) |

Todos los miembros usan autenticación de dos factores en GitHub y en SignPath.

## Privacidad

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

Este programa no transfiere ninguna información a otros sistemas conectados a la red, salvo que lo pida expresamente quien lo usa. En concreto: no usa internet, no tiene telemetría ni actualizaciones automáticas, y los documentos, la lista de datos detectados y la clave para revertir quedan en la computadora. Los componentes de terceros que incluye (Python, Tesseract, ONNX Runtime, PDFium y los demás de [TERCEROS.md](TERCEROS.md)) se usan sin conexión y tampoco envían datos.

## Desinstalación

No hay instalador. Para quitar el programa se borra su carpeta y, si se quiere, `%LOCALAPPDATA%\AnonimizadorJuridico`, donde quedan las preferencias y el registro técnico.
