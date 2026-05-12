# ADR-001 Spike Results

## Estado
Actualizado y parcialmente consolidado (2026-03-27)

## Decisiones ya tomadas
- Se confirma stack base con `uv` y Python 3.12.
- Se confirma scaffold `core + api + cli + spike`.
- Se fijan versiones via `uv.lock`.
- Se confirma `POST /extract` funcional minimo (multipart) con respuesta `results[]`.
- Se aplica fallback de deteccion MIME en Windows cuando `libmagic` no esta disponible.

## Aclaraciones de entorno (Windows)
- Advertencia de seguridad al usar `curl` en PowerShell:
  - No viene de la API.
  - Es por alias de `curl` -> `Invoke-WebRequest`, que advierte sobre parsing de scripts.
  - Mitigacion: usar `curl.exe`.
- `libmagic`:
  - Es la libreria del comando `file` para deteccion por firma binaria.
  - Es open source (ecosistema `file/libmagic` + wrapper `python-magic` MIT).
  - En Windows puede faltar DLL nativa; se implemento fallback para no romper runtime local.

## Resultados ejecutados

### OCR benchmark local (`spike/scripts/benchmark_ocr.py`)
- Se corrio benchmark en PDF escaneado real y PDF digital sintetico.
- Se probo `TableFormerMode` en `default` y `accurate`.
- Se registro cold start y warm runs.
- Resultado disponible en: `spike/results/benchmark_ocr_results.json`.
- Metricas RapidOCR (host actual):
  - cold start: ~19.5s
  - warm scanned: ~18.5s
  - warm digital: ~2.1s
  - tablas detectadas en PDF digital: 1
- `tesseract_cli` no disponible en host Windows por binario faltante.
- En iteraciones posteriores `easyocr` fue instalado y comparado, pero no mejoro de forma material la cobertura estructural frente a `rapidocr`.
- Decision local actual: mantener `rapidocr` como baseline open source por simplicidad y costo cero marginal.

### Benchmark administrado real (`spike/scripts/compare_pdf_ocr_backends.py`)

- Se corrio comparacion real sobre `documentos_ejemplo/prueba rethus 1.pdf`.
- Resultado disponible en `spike/results/compare_pdf_ocr_backends.json`.
- Backend administrado validado en el tenant actual: `mistral-document-ai-2512`.
- Resultado observado:
  - `rapidocr`: `28828.35 ms`, `2122 chars`, `2 tablas`, `3/3 paginas`
  - `mistral-document-ai-2512`: `3136.17 ms`, `2295 chars`, `4 tablas`, `3/3 paginas`
- Deltas porcentuales frente a RapidOCR:
  - latencia: `-89.12%`
  - speedup: `9.19x`
  - texto extraido: `+8.15%`
  - tablas detectadas: `+100%`
- Checklist manual de 20 campos visibles del PDF:
  - `rapidocr`: `7/20` campos, `35.00%`
  - `mistral-document-ai-2512`: `20/20` campos, `100.00%`
- Nota metodologica:
  - no existe ground truth etiquetado para ese PDF;
  - los porcentajes son metricas proxy de cobertura y rendimiento, no precision OCR absoluta;
  - la checklist manual agrega una precision funcional aproximada basada en campos clave del documento real.
- Hallazgo adicional:
  - el deployment `mistral-ocr-2512` devolvio `HTTP 500` en el recurso Azure actual;
  - por eso el modelo efectivamente validado y documentado en esta ADR es `mistral-document-ai-2512`.

### DOCX (`spike/scripts/validate_docx.py`)
- `paragraphs_python_docx`: 190
- `tables_python_docx`: 6
- `docx2python_sections`: 13
- `has_footnotes`: true
- `has_endnotes`: true
- `has_comments`: false

### XLSX (`spike/scripts/validate_xlsx.py`)
- Lectura en doble pasada funcionando (`data_only=False` y `data_only=True`).
- Se observaron merged ranges en varias hojas.
- Captura inicial de formula/cached/comment/hyperlink habilitada en script.
- Costo doble pasada medido en archivo real:
  - single pass: ~133ms
  - double pass total: ~189ms
  - overhead: ~55ms
- XLSM sintetico abre con `keep_vba=True` y `vba_archive_detected=True`.

### XLS / CSV / Encryption
- Corpus sintetico y protegido generado en `spike/corpus/`.
- XLS synthetic leido correctamente con `python-calamine` y `xlrd`.
- `python-calamine` via `to_python()` no devuelve formulas como texto (`=...` no detectado).
- Intento de normalizacion `XLS -> XLSX` con LibreOffice en host Windows actual: omitido por `soffice` no disponible en PATH.
- CSV synthetic procesado con DuckDB (`read_csv_auto`) en tres variantes.
- Preflight de cifrado validado:
  - `protected_sample.pdf` => `pdf_encrypted: True`
  - `protected_sample.xlsx` => `office_encrypted: True`
- Validacion de contrasena:
  - password faltante => no desbloquea
  - password incorrecta => no desbloquea
  - password correcta => desbloquea correctamente

## Bloqueos actuales
- Build Docker falla al exportar capa por I/O (`failed to extract layer ... input/output error`), asociado a alta presion de disco/capas pesadas.

## Proximo paso inmediato
1. Ejecutar `/extract` end-to-end con `mistral-document-ai-2512` como backend activo y validar respuesta canonica final.
2. Si se necesita OCR puro, revisar el deployment Azure de `mistral-ocr-2512` porque hoy responde `HTTP 500`.
3. Si el throughput sube, evaluar cola/worker por la cuota actual de 10 RPM.

## Documentacion tecnica consolidada

### Openpyxl: artefactos Tier 1 vs Tier 2

Tier 1 (expuesto en v1 como obligatorio):
- Valores por celda por doble pasada (formula y valor cacheado cuando aplica).
- Merged ranges por hoja.
- Comments por celda.
- Hyperlinks por celda.
- Propiedades de workbook y estado de hoja.

Tier 2 (expuesto cuando esta disponible, sin bloqueo de ruta):
- Named tables.
- Metadata de charts.
- Metadata de imagenes embebidas.
- Metadata de pivots.

Limitaciones observadas de openpyxl en practica:
- Algunos anchors/objetos ricos pueden traer tipos internos no serializables en JSON sin normalizacion.
- El parseo de charts/pivots depende de estructuras internas del archivo y puede variar por version de origen.

### DOCX: combinacion de extractores

Estrategia consolidada:
- `docx2python` como fuente principal para texto corrido, secciones logicas y piezas de documento extendidas.
- `python-docx` para estructura OOXML de bajo nivel: tablas, parrafos, propiedades y secciones.

Regla operativa:
- No se intenta forzar equivalencia 1:1 entre ambas librerias.
- Se prioriza cobertura total y trazabilidad de origen por campo extraido.

### CSV: edge cases documentados

Casos cubiertos y comportamiento esperado:
- Delimitador no estandar (`;`): DuckDB lo detecta automaticamente en corpus actual.
- Sin header: se generan columnas posicionales estables.
- UTF-8 y Latin-1: procesados sin fallback adicional en los samples actuales.

Riesgos conocidos para iteraciones futuras:
- Archivos con mezcla de encodings dentro del mismo documento.
- Filas con ancho extremadamente irregular (outliers de columnas).
- Campos multilinea con comillas mal balanceadas.
