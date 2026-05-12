# Manual Validation Guide (Phase 0)

Esta guia define los pasos manuales para validar resultados del spike antes de pasar a Fase 1/Fase 2.

## 1) OCR quality review (manual)

### Objetivo
Comparar calidad de texto y tablas entre backends OCR y modos de tabla.

### Archivos de entrada
- `spike/corpus/real/prueba rethus 1.pdf` (escaneado)
- `spike/corpus/synthetic/synthetic_digital_table.pdf` (digital)

### Comando
```powershell
python spike/scripts/benchmark_ocr.py
```

### Evidencia generada
- `spike/results/benchmark_ocr_results.json`

### Que revisar manualmente
- `text_preview` por corrida:
  - ruido OCR (caracteres raros)
  - palabras truncadas
  - columnas desalineadas
- `tables_detected`:
  - verificar si detecta las tablas esperadas
- `elapsed_ms`:
  - comparar tiempo cold vs warm

### Criterio de aprobacion
- El backend elegido debe:
  - extraer texto legible sin corrupcion evidente
  - detectar tablas principales del PDF de prueba
  - tener tiempo razonable en warm run

## 2) XLS fidelity (native vs normalized)

### Objetivo
Validar si `native_xls` es suficiente o si conviene normalizar con LibreOffice.

### Comando
```powershell
python spike/scripts/validate_xls.py
```

### Que revisar
- `calamine_formula_text_detected`:
  - debe ser `False` en `to_python()` para este caso
- `merged_ranges`:
  - confirmar que aparecen
- `libreoffice_normalization`:
  - si sale `skipped` por `soffice_not_found`, correr esta validacion en entorno con LibreOffice instalado y en PATH

### Criterio de decision
- Si necesitas formulas textuales en XLS legacy -> preferir `normalized_xls`.
- Si solo necesitas datos materializados y merges -> `native_xls` puede ser suficiente.

## 3) XLSX/XLSM double pass

### Objetivo
Confirmar costo y cobertura de doble pasada openpyxl.

### Comando
```powershell
python spike/scripts/validate_xlsx.py
```

### Que revisar
- `single_pass_ms` vs `double_pass_total_ms`
- `double_pass_extra_vs_single_ms`
- `artifacts` (formulas, cached_values, merged_ranges, comments, hyperlinks, named_tables)
- `vba_archive_detected` en XLSM

### Criterio de aprobacion
- Doble pasada debe funcionar sin errores
- Overhead aceptable para el tamano de archivo objetivo
- XLSM debe abrir con `keep_vba=True`

## 4) Encryption behavior

### Objetivo
Verificar estados esperados para password faltante/incorrecta/correcta.

### Comando
```powershell
python spike/scripts/validate_encryption.py
```

### Que revisar
- PDF:
  - `pdf_missing_password_unlock == False`
  - `pdf_wrong_password_unlock == False`
  - `pdf_correct_password_unlock == True`
- Office:
  - `office_missing_password_unlock == False`
  - `office_wrong_password_unlock == False`
  - `office_correct_password_unlock == True`

### Criterio de aprobacion
Comportamiento debe ser consistente para mapear luego a statuses:
- `needs_password`
- `invalid_password`
- `ok`

## 5) Registro de resultados

Al finalizar la validacion manual:
1. Actualizar `docs/adr/001-spike-results.md` con observaciones cualitativas.
2. Actualizar checkboxes en `document-processor-api-final-plan-v3.0.md`.
3. Congelar decision OCR default y decision XLS native vs normalized.

## 6) Auditoria de temporales

### Objetivo
Confirmar que extractores y pruebas no dejan archivos temporales persistentes.

### Cobertura actual auditada
- `core/extractors/xlsx_extractor.py`: usa `mkstemp` + `finally` con `os.unlink`.
- `core/extractors/xls_extractor.py`: elimina temporales de conversion/fallback en `finally`.
- `core/extractors/pdf_extractor.py`: limpieza de archivos temporales en `finally`.
- `core/extractors/docx_extractor.py`: usa `docx2python` con context manager para evitar handle leaks en Windows.

### Validacion operativa recomendada
1. Ejecutar `python scripts/e2e_docker_corpus.py`.
2. Verificar que al finalizar `docker compose down` no queden contenedores ni volumenes activos.
3. En host Windows, revisar que no aparezcan residuos en `%TEMP%` con timestamp reciente del proceso.

### Criterio de aprobacion
- No hay residuos temporales relevantes tras pruebas locales y E2E Docker.
- No se reproducen errores de archivo en uso al borrar temporales en Windows.
