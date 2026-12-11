# Anonimizador Jurídico

Programa gratuito y de código abierto para Windows que anonimiza datos personales en documentos jurídicos sin sacarlos de la computadora. Pensado para quien ejerce el derecho en Costa Rica, sirve también con documentos en inglés y francés.

**[Descargar la última versión](../../releases/latest)** · [Code signing policy](CODE_SIGNING_POLICY.md) · [Licencia MIT](LICENSE) · [Componentes de terceros](TERCEROS.md)

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/). La firma de código es gratuita, provista por SignPath.io con certificado de SignPath Foundation ([política de firma](CODE_SIGNING_POLICY.md)).

## Qué hace

- Lee Word, PowerPoint, Excel, PDF (también escaneados), RTF, imágenes y texto, hasta 400 MB y más por archivo. Los formatos antiguos (.doc, .xls, .ppt, .odt) se convierten solos si hay Office o LibreOffice.
- Detecta nombres, cédulas, DIMEX, pasaportes, teléfonos, correos, direcciones, fincas, planos, placas, cuentas, fechas de nacimiento y datos sensibles del artículo 3 de la Ley N.° 8968 (salud, vida sexual, origen étnico, religión, política, condición socioeconómica), además de datos de personas menores de edad.
- La búsqueda profunda sigue una guía ABC y agrega lo que identifica sin nombre: cargo, dependencia, cantón, fechas, número de oficio, logos, firmas, sellos y rostros.
- Muestra cada dato en su contexto y en la página, y deja decidir uno por uno qué se tacha.
- Entrega PDF con OCR completo en todas las páginas, documentos de Office con su formato intacto y una bitácora con la huella SHA-256 de cada archivo.
- Opción de ida y vuelta con una IA externa: se anonimiza, se consulta y la respuesta se restaura con los nombres reales, sin que la clave salga de la computadora.
- Ventana en español, inglés y francés, con letra grande y ajustable.

## Cómo se usa

1. Descargue `AnonimizadorJuridico-<versión>.zip` desde [Releases](../../releases/latest).
2. Clic derecho sobre el .zip > Propiedades > marque «Desbloquear» > Aceptar. Luego «Extraer todo».
3. Doble clic en `Anonimizador.exe`. No se instala nada: funciona desde cualquier carpeta o memoria USB, en Windows 10 y 11 de 64 bits.

El detalle está en [LEAME.txt](LEAME.txt).

## Privacidad

El programa no usa internet. No hay telemetría, cuentas ni actualizaciones automáticas: los documentos y todo lo que se detecta en ellos quedan en la computadora. Ver [Code signing policy](CODE_SIGNING_POLICY.md#privacidad).

## Compilar desde el código

En Linux (Ubuntu 24.04 o similar), con `curl`, `p7zip-full`, `mingw-w64` y Python 3:

```sh
sh descargar_piezas.sh /tmp/win      # piezas de terceros, comprobadas por SHA-256
PIEZAS=/tmp/win sh empaquetar.sh dist/AnonimizadorJuridico
```

El mismo proceso corre en GitHub Actions ([compilar.yml](.github/workflows/compilar.yml)) para cada versión publicada.

Pruebas: `python3 -m pytest tests`.

## Licencia

MIT, © 2026 Edward Cortés García. Los componentes de terceros conservan sus licencias ([TERCEROS.md](TERCEROS.md)).
