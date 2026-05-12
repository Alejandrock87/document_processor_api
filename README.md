# Document Processor

Extraccion documental determinista por formato con arquitectura `core + api`. La ruta principal sigue siendo open source, pero para PDF escaneado complejo ahora existe una ruta administrada opcional en Azure AI Foundry usando `mistral-document-ai-2512`.

## Estado actual

- Formatos soportados: PDF, DOCX, XLS, XLSX, XLSM y CSV.
- API canonica `results[]` operativa.
- Preflight de cifrado para PDF y Office.
- Backends PDF disponibles:
	- local baseline: `rapidocr`
	- administrado: `mistral_azure`
- Modelo validado hoy en Azure: `mistral-document-ai-2512`.

## Estructura del proyecto

- `core/`: sniffers, extractores, normalizacion y servicios.
- `api/`: FastAPI, startup, health y `POST /extract`.
- `tests/`: unitarios, integracion, golden y benchmark smoke.
- `spike/`: corpus, scripts y reportes tecnicos.
- `scripts/`: utilidades operativas.

La arquitectura detallada con diagrama de flujo de la API esta documentada en `RESUMEN_TECNICO_SOLUCION.md`.

`spike/` no forma parte del runtime de la API. Se usa para benchmark, validacion manual, corpus de prueba y evidencia tecnica de decisiones. La API puede correr sin depender de `spike/`, y sus montajes en `docker-compose.yml` son solo apoyo operativo.

## Setup local

Usa siempre el entorno virtual dentro de `document-processor/`. No uses el `.venv` de la raiz del workspace.

En este workspace existen dos entornos virtuales:

- `E:\SISTRAN 2026\API_Document_Intelligence\.venv`
- `E:\SISTRAN 2026\API_Document_Intelligence\document-processor\.venv`

El correcto para este proyecto es el segundo.

```powershell
cd "e:\SISTRAN 2026\API_Document_Intelligence\document-processor"
uv sync
.\.venv\Scripts\Activate.ps1
python -c "import sys; print(sys.executable)"
```

La salida debe apuntar a `document-processor\.venv\Scripts\python.exe`.

Verificacion rapida adicional:

```powershell
Get-Command python | Select-Object -ExpandProperty Source
```

La ruta debe terminar en `document-processor\.venv\Scripts\python.exe`.

## VS Code y `.env`

El workspace ya queda configurado para usar `document-processor/.env` tanto en Python como en terminales nuevas de VS Code.

Referencias actuales del workspace:

- `.vscode/settings.json` apunta a `document-processor/.venv/Scripts/python.exe`.
- `document-processor/.vscode/settings.json` tambien apunta a `document-processor/.venv/Scripts/python.exe`.

Si te aparece el aviso de que la inyeccion del `.env` estaba deshabilitada:

1. cierra las terminales abiertas;
2. ejecuta `Developer: Reload Window`;
3. abre una terminal nueva.

## Ejecutar desde VS Code

Flujo recomendado desde la terminal integrada de VS Code en Windows:

```powershell
cd "e:\SISTRAN 2026\API_Document_Intelligence\document-processor"
.\.venv\Scripts\Activate.ps1
python -c "import sys; print(sys.executable)"
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

Si prefieres evitar cualquier ambiguedad del `python` activo:

```powershell
cd "e:\SISTRAN 2026\API_Document_Intelligence\document-processor"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

## Ejecutar o reiniciar la API

Forma recomendada en Windows:

```powershell
cd "e:\SISTRAN 2026\API_Document_Intelligence\document-processor"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

Si el puerto `8000` ya esta ocupado:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8001 --reload
```

Verificacion:

```powershell
curl.exe http://localhost:8001/health
```

Debes ver:

- `default_ocr_backend: "mistral_azure"` si estas usando Azure;
- `docling_ready: true` si activaste `DP_PREWARM_RAPIDOCR_BACKEND=true` para responder mas rapido a overrides `rapidocr`;
- `mistral_azure_configured: true`;
- `mistral_azure_ready: true`.

Si trabajas sin Azure, el backend PDF soportado en local es `rapidocr`.

## Despliegue Docker desde VS Code

Si vas a desplegar la API desde la terminal integrada de VS Code en la VM:

```powershell
cd "e:\SISTRAN 2026\API_Document_Intelligence\document-processor"
docker compose up -d --build
docker compose ps
docker compose logs -f document-processor
```

Verificacion posterior al despliegue:

```powershell
curl.exe http://localhost:8000/health
```

Para detener o reiniciar:

```powershell
docker compose stop
docker compose up -d
```

Para recrear el contenedor despues de cambios de imagen o variables:

```powershell
docker compose down
docker compose up -d --build
```

## Llevar la API a otro equipo

La forma correcta depende de si quieres mover el codigo fuente o mover una imagen Docker ya construida.

### Opcion recomendada: mover codigo fuente y reconstruir alla

Para otro equipo, no conviene llevar el `.venv` de este proyecto dentro de un `.rar` y reutilizarlo como si fuera portable.

Motivos:

- el `.venv` guarda rutas absolutas y binarios del sistema donde fue creado;
- en Windows puede quedar amarrado a una ruta distinta, a otra version de Python o a otro estado del sistema;
- en Linux o dentro de Docker ese `.venv` de Windows no sirve;
- ya vimos en este proyecto un caso real donde un `.venv` quedo inconsistente aunque la metadata del paquete seguia presente.

Lo correcto es llevar solo el proyecto y reconstruir dependencias en el equipo destino.

Flujo recomendado:

1. copiar el repo completo sin `document-processor/.venv`, sin caches y sin artefactos temporales;
2. instalar Docker Desktop o Docker Engine en el equipo destino;
3. copiar tambien el archivo `.env` correcto para ese entorno;
4. desde `document-processor/`, ejecutar `docker compose up -d --build`.

Con Docker no necesitas activar ningun entorno virtual local para levantar el servicio. El contenedor crea su propio entorno dentro de la imagen durante el build.

### Si tambien quieres desarrollo local en ese otro equipo

En ese caso si debes crear un entorno virtual nuevo alla, no copiar el viejo.

Ejemplo:

```powershell
cd "e:\ruta\document-processor"
uv sync
.\.venv\Scripts\Activate.ps1
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

Si el otro equipo usa solo Docker, este paso no hace falta.

### Opcion mas rapida cuando no quieres reconstruir todo: mover la imagen Docker

Si quieres evitar en el otro equipo el tiempo grande de `docker compose up -d --build`, puedes exportar la imagen ya construida aqui y cargarla alla.

Ejemplo en el equipo origen:

```powershell
docker image save document-processor-document-processor:latest -o document-processor-image.tar
```

Ejemplo en el equipo destino:

```powershell
docker load -i document-processor-image.tar
```

Luego puedes levantar el servicio con un compose que use `image:` en vez de `build:`, o etiquetar la imagen con el nombre esperado por tu `docker-compose.yml`.

Esto sirve especialmente cuando:

- el otro equipo tiene internet limitado;
- no quieres volver a descargar `torch`, `docling` y dependencias pesadas;
- quieres desplegar exactamente la misma imagen validada aqui.

### Que debes llevar al otro equipo

Minimo:

- el codigo fuente del proyecto;
- `docker-compose.yml`;
- `Dockerfile`;
- `pyproject.toml`;
- `uv.lock`;
- el archivo `.env` con la configuracion correcta;
- acceso de red a Azure AI Foundry si vas a usar `mistral_azure`.

No hace falta llevar:

- `document-processor/.venv`;
- caches de `pytest`, `ruff` o `__pycache__`;
- resultados de `spike/` si no los necesitas como evidencia tecnica;
- la carpeta `.git` si solo vas a desplegar y no a seguir desarrollando alli.

### Que revisar en el equipo destino

- que Docker funcione bien y tenga suficiente disco libre;
- que el puerto `8000` este disponible o ajustar el mapeo;
- que el `.env` tenga las variables `DP_*` correctas;
- que si usas `mistral_azure`, el endpoint, key y modelo sean validos desde ese equipo;
- que si vas a usar `n8n` en otra Compose, la ruta de consumo siga siendo `http://host.docker.internal:8000/extract` o una red compartida equivalente.

## Rendimiento observado en Docker

Mediciones recientes hechas contra la API corriendo en Docker sobre este workspace y usando el PDF real `documentos_ejemplo/prueba rethus 1.pdf`:

- `docker compose up -d --build`: `711.988 s` en la medicion reciente de este entorno Windows + Docker Desktop.
- `POST /extract` con `x-pdf-backend: rapidocr` en el primer request despues del arranque, con prewarm activo: `18.789 s`.
- `POST /extract` con `x-pdf-backend: rapidocr` con el backend ya caliente: `14.493 s`.
- `POST /extract` con `x-pdf-backend: mistral_azure`: `3.670 s`.

Referencia historica util:

- antes del prewarm real de Docling/RapidOCR, el primer `rapidocr` despues de reiniciar el contenedor se observo entre `34 s` y `38 s` en este mismo despliegue.

Lectura correcta de esos tiempos:

- el tiempo de `docker compose up -d --build` esta dominado por el build de la imagen, no por el arranque de Uvicorn;
- la imagen actual pesa alrededor de `13.7 GB`;
- solo la capa copiada de `/app/.venv` ocupa alrededor de `8.09 GB`;
- la capa de sistema con `libreoffice`, `libmagic1`, `libgl1` y utilidades base ocupa alrededor de `776 MB`;
- el resto del tiempo de build se va principalmente en `uv sync`, dependencias pesadas de Docling/Torch y en exportar/desempaquetar la imagen final.

Para acelerar `rapidocr` en despliegues donde el backend por defecto sea `mistral_azure` pero igual quieras forzar `rapidocr` desde `n8n`, el compose queda configurado con:

```dotenv
DP_PREWARM_RAPIDOCR_BACKEND=true
```

Con eso la API inicializa Docling/RapidOCR al arrancar y evita que el primer request por override pague toda la inicializacion del backend local.

Si quieres bajar mas el tiempo de `rapidocr`, las opciones reales son estas:

- mantener `rapidocr` caliente con prewarm y evitar reinicios frecuentes del contenedor;
- dedicar mas CPU al contenedor o moverlo a una VM con mas vCPU, porque la ruta local esta corriendo 100% en CPU;
- aceptar un trade-off de calidad reduciendo el trabajo de Docling sobre tablas o layout, si mas adelante decidimos exponer ese tuning como configuracion.

## `cv2` / OpenCV en este proyecto

`rapidocr` depende de `opencv-python`, que expone el modulo `cv2`. Ese punto ya quedo revisado tecnicamente y operativamente:

- en el entorno local el fallo original no era de licencia ni de compatibilidad, sino una instalacion corrupta de `opencv-python` donde faltaba el modulo fisico `cv2`;
- despues de reinstalar `opencv-python==4.13.0.92` y `rapidocr==3.7.0`, `cv2` volvio a cargar correctamente;
- dentro de Docker tambien quedo validado con import real de `cv2` y `rapidocr`.

Licencia y compatibilidad:

- el paquete `opencv-python` se distribuye como wrapper Python del proyecto OpenCV;
- el wrapper incluye texto de licencia MIT;
- el binario redistribuido de OpenCV dentro de `cv2/` se entrega bajo Apache 2.0 y con archivo adicional de terceros `LICENSE-3RD-PARTY.txt`;
- para el uso actual del proyecto, esta dependencia es compatible con un despliegue comercial interno o propietario, porque no obliga a abrir el codigo de la API.

En resumen: `cv2` ya esta analizado, validado en runtime local y Docker, y su perfil de licencia es compatible con las necesidades actuales del proyecto.

## Configuracion Azure AI Foundry

Configuracion minima en `.env`:

```dotenv
DP_DEFAULT_OCR_BACKEND=mistral_azure
DP_PREWARM_RAPIDOCR_BACKEND=false
DP_MISTRAL_AZURE_ENDPOINT=https://YOUR-RESOURCE.services.ai.azure.com/providers/mistral/azure/ocr
DP_MISTRAL_AZURE_API_KEY=replace-with-your-key
DP_MISTRAL_AZURE_MODEL=mistral-document-ai-2512
DP_MISTRAL_AZURE_API_VERSION=2024-05-01-preview
```

Notas:

- la API key va en `DP_MISTRAL_AZURE_API_KEY`;
- el endpoint es el de OCR del proveedor Mistral en Azure AI Foundry;
- el modelo validado en este proyecto es `mistral-document-ai-2512`;
- `DP_PREWARM_RAPIDOCR_BACKEND=true` sirve cuando el default es `mistral_azure` pero igual quieres responder rapido a overrides `x-pdf-backend: rapidocr`;
- `mistral-ocr-2512` no se deja como ejemplo porque en las pruebas reales devolvio `HTTP 500` desde el servicio Azure del tenant actual.
- si usas Docker, el `.env` debe entrar al contenedor via `env_file` o `environment`; no basta con que exista solo en el host.

Referencia base: `.env.example`.

## Endpoints

- `GET /health`
- `POST /extract`

`POST /extract` soporta:

- multipart/form-data con `files`
- octet-stream con `x-filename`
- JSON con `files[].content_base64`

Override opcional para PDF por request:

- header `x-pdf-backend: rapidocr`
- header `x-pdf-backend: mistral_azure`

Si no se envia ese header, la API usa `DP_DEFAULT_OCR_BACKEND`.

## Integracion con n8n

Para el escenario actual, donde `n8n` corre en otro `docker compose` en la misma VM Windows con Docker Desktop, la forma mas simple es consumir la API usando:

```text
http://host.docker.internal:8000/extract
```

No uses `http://localhost:8000/extract` dentro del contenedor de `n8n`, porque `localhost` alli apunta al propio contenedor de `n8n`.

### Recomendacion de uso en n8n

- usa un solo archivo por request;
- usa `POST /extract` para todos los formatos;
- deja que la API detecte `docx`, `xlsx`, `xls`, `csv` y `pdf` por tipo real;
- usa el header `x-pdf-backend` solo cuando quieras forzar el backend de PDF.

Configuracion base recomendada del nodo `HTTP Request` en `n8n`:

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Timeout: `240000` ms o superior si esperas PDF pesados

Sobre el campo binario:

- en muchos flujos de `n8n` el archivo llega en la propiedad binaria `data`;
- si en tu flujo el binario llega con otro nombre, usa ese nombre en `Input Data Field Name`.

Headers comunes recomendados:

- `content-type: application/octet-stream`
- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.pdf'}}`

Si el archivo viene protegido con contrasena:

- `x-file-password: {{$json.password}}`

### Ejemplo n8n: PDF usando el backend por defecto de la API

Usa esta configuracion cuando quieras que el flujo respete `DP_DEFAULT_OCR_BACKEND` y no fuerce backend.

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Headers:
	- `content-type: application/octet-stream`
	- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.pdf'}}`

En este modo:

- si la API esta desplegada con `DP_DEFAULT_OCR_BACKEND=rapidocr`, el PDF ira por local;
- si la API esta desplegada con `DP_DEFAULT_OCR_BACKEND=mistral_azure`, el PDF ira por Azure.

### Ejemplo n8n: PDF por Azure Mistral

Usa esta configuracion cuando quieras forzar Azure para ese PDF aunque el backend por defecto del despliegue sea otro.

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Timeout: `240000`
- Headers:
	- `content-type: application/octet-stream`
	- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.pdf'}}`
	- `x-pdf-backend: mistral_azure`

Si el PDF tiene contrasena:

- `x-file-password: {{$json.password}}`

### Ejemplo n8n: PDF local con RapidOCR

Usa esta configuracion cuando quieras forzar procesamiento local para ese PDF aunque el backend por defecto del despliegue sea Azure.

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Timeout: `240000`
- Headers:
	- `content-type: application/octet-stream`
	- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.pdf'}}`
	- `x-pdf-backend: rapidocr`

### Ejemplo n8n: PDF con contrasena y override explicito

Si el flujo necesita mandar un PDF protegido y ademas elegir el backend:

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Timeout: `240000`
- Headers:
	- `content-type: application/octet-stream`
	- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.pdf'}}`
	- `x-file-password: {{$json.password}}`
	- `x-pdf-backend: mistral_azure`

Si quieres el mismo escenario pero local, cambia solo:

- `x-pdf-backend: rapidocr`

### Ejemplo n8n: PDF por multipart/form-data

La opcion recomendada en este proyecto es `application/octet-stream`, pero si tu flujo ya trabaja naturalmente con multipart tambien puedes usarlo.

Configuracion orientativa del nodo `HTTP Request`:

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `Form-Data`
- Parameter tipo archivo:
	- Name: `files`
	- Type: `n8n Binary File`
	- Input Data Field Name: `data`
- Parameter opcional tipo texto:
	- Name: `manifest`
	- Value: `{"files":[{"filename":"{{$binary.data.fileName || 'archivo.pdf'}}","client_file_id":"pdf-001","password":"{{$json.password}}"}]}`
- Headers opcionales:
	- `x-pdf-backend: mistral_azure`

Usa multipart solo si de verdad necesitas enviar varios archivos o un `manifest`. Para un archivo por request, `application/octet-stream` es mas simple.

### Ejemplo n8n: Word, Excel o CSV

Para `docx`, `xlsx`, `xls` o `csv` no necesitas override.

- Method: `POST`
- URL: `http://host.docker.internal:8000/extract`
- Send Body: `true`
- Body Content Type: `n8n Binary File`
- Input Data Field Name: `data`
- Response Format: `JSON`
- Headers:
	- `content-type: application/octet-stream`
	- `x-filename: {{$binary.data.fileName || $json.fileName || 'archivo.xlsx'}}`

La API detecta el tipo real del archivo y enruta internamente al extractor correcto.

### Ejemplo de respuesta esperada

La respuesta siempre tiene la misma forma base:

```json
{
	"request_id": "...",
	"schema_version": "3.0.0",
	"results": [
		{
			"status": "ok",
			"input": {
				"filename": "archivo.pdf",
				"detected_type": "pdf"
			},
			"extraction": {
				"route": "pdf_extractor",
				"warnings": []
			},
			"content": {
				"raw": {},
				"normalized": {},
				"summary": {}
			}
		}
	]
}
```

En `n8n`, normalmente te interesara leer `results[0].status`, `results[0].input.detected_type`, `results[0].extraction.warnings` y `results[0].content.summary`.

## Comparacion real: RapidOCR vs Azure Mistral Document AI

Para la comparativa ampliada de alternativas, licencias, implicaciones de uso y glosario de terminos como `JSON canonico`, ver `RESUMEN_TECNICO_SOLUCION.md`.

Script:

```powershell
.\.venv\Scripts\python.exe spike/scripts/compare_pdf_ocr_backends.py
```

Reporte:

- `spike/results/compare_pdf_ocr_backends.json`

PDF usado:

- `documentos_ejemplo/prueba rethus 1.pdf`

### Tabla comparativa

| Backend | Modelo | Tiempo total | Paginas | Texto extraido | Tablas detectadas | Cobertura de paginas | Observacion |
|---|---|---:|---:|---:|---:|---:|---|
| RapidOCR | local | 28828.35 ms | 3 | 2122 chars | 2 | 100% | baseline local CPU |
| Mistral Azure | mistral-document-ai-2512 | 3136.17 ms | 3 | 2295 chars | 4 | 100% | backend administrado validado |

### Porcentajes y metricas proxy

No existe ground truth etiquetado para este PDF, por lo tanto estos porcentajes son metricas proxy de cobertura y rendimiento, no precision OCR absoluta.

| Metrica proxy | Resultado |
|---|---:|
| Reduccion de latencia | 89.12% |
| Aceleracion total | 9.19x |
| Incremento de texto extraido | 8.15% |
| Incremento de tablas detectadas | 100.00% |
| Cobertura de paginas procesadas | 100.00% |

### Precision funcional aproximada por checklist manual

Adicionalmente se hizo una comparacion manual contra 20 campos visibles y relevantes del PDF, por ejemplo:

- identificacion `52045135`
- nombre completo `SANDRA JOANNA BARRERA LATORRE`
- estado `Vigente`
- profesion `MEDICINA`
- especializacion `ESPECIALIZACION EN GINECOLOGIA Y OBSTETRICIA`
- lugar `MONIQUIRÁ`
- fechas de SSO `1996-01-02` y `1997-01-15`

Esta tabla mide cobertura funcional de informacion clave del documento, no precision OCR cientifica por caracter.

| Backend | Campos encontrados | Total campos | Precision funcional proxy |
|---|---:|---:|---:|
| RapidOCR | 7 | 20 | 35.00% |
| Mistral Azure | 20 | 20 | 100.00% |

### Lectura funcional de la prueba

- `mistral-document-ai-2512` fue mas rapido en esta corrida.
- extrajo mas texto util del PDF escaneado.
- detecto mas tablas que `rapidocr`.
- en la checklist manual de campos clave recupero toda la informacion principal del documento, mientras que `rapidocr` perdio identificacion, nombre completo y parte del SSO.
- la mejora observada es suficiente para justificar su uso en PDFs escaneados complejos.

## Calidad local

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/benchmarks/golden_diff_report.py
```

Estado actual validado:

- `pytest`: verde
- `ruff`: verde
- comparacion PDF real: ejecutada y reportada
- prueba E2E por Docker sobre corpus: `6/6` casos aprobados

## Docker

La imagen mantiene `libreoffice` como herramienta disponible para una futura normalizacion `.xls -> .xlsx`; `tesseract-ocr` ya no se instala porque no es parte del stack activo.

```powershell
docker compose up --build
```

Build rapido sin preload OCR:

```powershell
docker build --build-arg PRELOAD_OCR_MODELS=0 -t document-processor:dev .
```

Notas de compose:

- el contenedor debe recibir variables `DP_*` via `env_file` o `environment`;
- `DP_REQUIRE_LIBMAGIC=true` es el nombre correcto de la variable para Docker;
- `spike/corpus` y `spike/results` se montan solo como apoyo operativo para benchmark y validacion manual, no porque la API los necesite para correr;
- `DP_MAX_FILES_PER_REQUEST=1` esta alineado con integraciones donde `n8n` procesa un documento por request.

## Notas operativas

- usa `curl.exe` en PowerShell para evitar el alias de `Invoke-WebRequest`;
- en este workspace existen dos `.venv`; para este proyecto solo debe usarse `document-processor\.venv`;
- si aparece `No module named uvicorn`, normalmente estas usando el entorno equivocado o arrancando desde la carpeta padre;
- `python-magic` puede no estar disponible en Windows y el proyecto tiene fallback de sniffing;
- si Docker llena disco, limpia cache con `docker builder prune -af` y `docker image prune -af`.
