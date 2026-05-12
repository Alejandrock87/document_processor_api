# Resumen técnico de la solución

## 1. Objetivo

Construir una API de extraccion documental por formato que:

- reciba uno o varios archivos por solicitud;
- detecte el tipo real de archivo sin confiar solo en la extension;
- soporte PDF, DOCX, XLSX, XLSM, XLS y CSV;
- entregue un JSON canonico y consistente;
- maneje archivos cifrados o protegidos con contrasena;
- sea portable en Docker y desplegable en VM de Azure.

La decision de arquitectura fue mantener una base local open source y dejar disponible una ruta administrada para los casos donde la calidad OCR local no fuese suficiente, especialmente PDF escaneado complejo.

En la implementacion actual, esa intencion todavia no se traduce en un enrutamiento automatico por documento: la seleccion del backend PDF sigue siendo global por configuracion y se define al iniciar la API.

## 2. Estado actual del proyecto

La solucion ya tiene implementado y validado:

- API FastAPI con `GET /health` y `POST /extract`;
- contrato canonico `results[]` para multiples archivos;
- sniffing MIME real con `libmagic` cuando esta disponible;
- preflight de cifrado para PDF y archivos Office;
- extractores por formato para PDF, DOCX, XLSX/XLSM, XLS y CSV;
- logging estructurado;
- Docker multi-stage;
- pruebas unitarias y validacion end-to-end.

Para PDF, el stack activo quedo reducido a solo dos rutas:

- `rapidocr` como baseline local open source;
- `mistral_azure` como backend administrado opcional.

Punto importante de estado real:

- hoy la API no detecta automaticamente si un PDF es digital o escaneado antes de elegir backend;
- `DP_DEFAULT_OCR_BACKEND=rapidocr` hace que todos los PDF de ese despliegue pasen por Docling + RapidOCR;
- `DP_DEFAULT_OCR_BACKEND=mistral_azure` hace que todos los PDF de ese despliegue pasen por Azure AI Foundry + Mistral.

## 3. Arquitectura final

### 3.1 Estructura

- `core/`: extractores, sniffers, normalizacion y servicios;
- `api/`: FastAPI, startup, health y `POST /extract`;
- `scripts/`: utilidades operativas;
- `tests/`: unitarias, integracion y benchmark smoke;
- `spike/`: corpus, scripts comparativos y reportes tecnicos.

El directorio `spike/` no es parte del runtime obligatorio de la API. Se conserva para benchmark, validacion manual, corpus de prueba y respaldo tecnico de decisiones de arquitectura.

### 3.2 Diagrama de arquitectura

```mermaid
flowchart TD
	A[Cliente o sistema integrador] --> B[FastAPI /extract]
	B --> C[Sniffing y preflight<br/>tipo real, MIME, cifrado]
	C --> D{Tipo de archivo}

	D -->|CSV| E[CsvExtractor<br/>DuckDB]
	D -->|DOCX| F[DocxExtractor<br/>docx2python + python-docx]
	D -->|XLSX/XLSM| G[XlsxExtractor<br/>openpyxl]
	D -->|XLS| H[XlsExtractor<br/>calamine, xlrd y LibreOffice opcional]
	D -->|PDF| I{Backend PDF configurado<br/>por startup}

	I -->|rapidocr| J[PdfExtractor local<br/>Docling + RapidOCR]
	I -->|mistral_azure| K[MistralAzureOcrClient<br/>Azure AI Foundry]

	E --> L[Normalizacion por extractor]
	F --> L
	G --> L
	H --> L
	J --> L
	K --> L

	L --> M[Respuesta JSON canonica<br/>request_id y results array]
	M --> N[Sistema que consume la API]
```

Este diagrama representa la arquitectura realmente implementada hoy: una sola entrada API, deteccion real del tipo de archivo, enrutamiento por formato y salida JSON uniforme aunque el backend PDF cambie.

Nota operativa importante sobre PDF:

- la bifurcacion entre `rapidocr` y `mistral_azure` no ocurre por analisis del documento en cada request;
- la seleccion se resuelve al iniciar la API segun `DP_DEFAULT_OCR_BACKEND`;
- no existe todavia un modo `auto` que deje PDF digital en local y envie solo PDF escaneado a Azure.

### 3.3 Extraccion por formato

- PDF local: Docling + RapidOCR + ONNX Runtime;
- PDF administrado: Azure AI Foundry + `mistral-document-ai-2512`;
- DOCX: `docx2python` + `python-docx`;
- XLSX/XLSM: `openpyxl`;
- XLS: `python-calamine` + `xlrd` + normalizacion opcional con `libreoffice` a `.xlsx`;
- CSV: `duckdb`.

En la implementacion actual, tanto la ruta local como la administrada atienden cualquier PDF cuando ese backend esta activo. La diferencia entre PDF digital y PDF escaneado hoy influye en costo y rendimiento observados, pero no en la decision de enrutamiento.

### 3.4 Contrato de salida

Todos los extractores devuelven la misma base:

- `raw`;
- `normalized`;
- `summary`.

La API empaqueta eso en `results[]`, de forma que el backend PDF puede cambiar sin romper el contrato para los sistemas que consumen la API.

La implementacion actual ya permite forzar el backend PDF por request mediante el header `x-pdf-backend` con valores `rapidocr` o `mistral_azure`. Si no se envia ese header, la API usa el backend configurado globalmente en `DP_DEFAULT_OCR_BACKEND`.

### 3.5 Glosario rapido

- JSON canonico: respuesta JSON con la misma estructura general para cualquier formato o backend, de forma que los consumidores de la API no tengan que reescribir su integracion cada vez que cambia el extractor interno.
- Baseline local: ruta por defecto que corre dentro de la propia infraestructura del proyecto y que, en este caso, se apoya en componentes open source.
- Ruta administrada: backend externo operado por un proveedor cloud, consumido por API y facturado por uso.
- Precision funcional proxy: indicador practico basado en checklist manual de campos relevantes; mide recuperacion util del documento, no precision OCR cientifica por caracter ni metrica de benchmark estandarizada.
- Fallback: ruta secundaria definida como patron de resiliencia o evolucion. En la implementacion actual del backend PDF aun no existe fallback automatico por documento.

## 4. Stack tecnologico realmente usado

### 4.1 API y configuracion

- Python 3.12 en runtime de proyecto;
- FastAPI;
- Uvicorn;
- Pydantic v2 y `pydantic-settings`.

### 4.2 Extraccion y seguridad

- Docling;
- RapidOCR;
- ONNX Runtime;
- `docx2python`;
- `python-docx`;
- `openpyxl`;
- `python-calamine`;
- `xlrd`;
- `duckdb`;
- `pypdf[crypto]`;
- `msoffcrypto-tool`;
- `python-magic` / `libmagic`;
- `defusedxml`;
- `charset-normalizer`.

### 4.3 Soporte operativo

- Docker;
- Docker Compose;
- `pytest`;
- `ruff`;
- logging estructurado JSON.

### 4.4 Nota sobre `cv2` / OpenCV

La ruta local `rapidocr` depende en runtime de `opencv-python`, que expone el modulo `cv2`.

Puntos verificados:

- `cv2` ya fue validado tanto en el entorno local correcto como dentro de Docker;
- el incidente observado en Windows no fue un problema de la API ni del contenedor, sino una instalacion local corrupta de `opencv-python` donde existia la metadata del paquete pero faltaba el modulo fisico `cv2`;
- despues de reinstalar `opencv-python==4.13.0.92` y `rapidocr==3.7.0`, la ruta local quedo operativa otra vez.

Licencia y encaje para el proyecto:

- el wrapper `opencv-python` incluye licencia MIT;
- el binario redistribuido de OpenCV bajo `cv2/` se entrega bajo Apache 2.0 y trae archivo de terceros `LICENSE-3RD-PARTY.txt`;
- para el uso actual de esta API, ese perfil de licencia es compatible con despliegue comercial y no obliga a publicar el codigo fuente del proyecto.

## 5. Componentes retirados del stack activo

Ya no forman parte del stack operativo para PDF ni de la imagen objetivo:

- `easyocr`;
- `tesseract` / `tesseract_cli` como backends expuestos por la API;
- `mammoth`.

Razon tecnica:

- no entregaron una mejora material frente a `rapidocr` en la prueba real del PDF escaneado;
- aumentaban peso de dependencias o complejidad operativa;
- mantener varias ramas OCR activas elevaba el costo de soporte, pruebas y documentacion sin mejorar el contrato ni el resultado funcional.

Nota importante:

- `libreoffice` se mantiene en Docker como herramienta disponible para una futura normalizacion `.xls -> .xlsx`, pero esa ruta no esta implementada en v1;
- hoy el extractor `.xls` opera con `python-calamine` y `xlrd` sin invocar LibreOffice de forma automatica.

## 6. Configuracion operativa vigente

### 6.1 Local open source

Configuracion valida para operar todos los PDF con la ruta local:

```dotenv
DP_DEFAULT_OCR_BACKEND=rapidocr
```

### 6.2 Azure AI Foundry

Configuracion minima para activar el backend administrado para todos los PDF del despliegue actual:

```dotenv
DP_DEFAULT_OCR_BACKEND=mistral_azure
DP_MISTRAL_AZURE_ENDPOINT=https://YOUR-RESOURCE.services.ai.azure.com/providers/mistral/azure/ocr
DP_MISTRAL_AZURE_API_KEY=replace-with-your-key
DP_MISTRAL_AZURE_MODEL=mistral-document-ai-2512
DP_MISTRAL_AZURE_API_VERSION=2024-05-01-preview
```

Puntos clave:

- la clave va en `DP_MISTRAL_AZURE_API_KEY`;
- el endpoint es la puerta de acceso de Azure AI Foundry al modelo OCR del proveedor Mistral;
- el modelo validado en este proyecto es `mistral-document-ai-2512`.

Nota de comportamiento actual:

- si `DP_DEFAULT_OCR_BACKEND=mistral_azure`, la API envia cualquier PDF al servicio administrado;
- no existe todavia una regla interna que reserve Azure solo para PDF escaneado y mantenga PDF digital en local.
- el header `x-pdf-backend` permite override explicito por request para PDF, util para integraciones como n8n sin necesidad de duplicar despliegues.

### 6.3 Entorno virtual y VS Code

En el workspace existen dos carpetas `.venv`, pero para este proyecto la correcta es:

- `E:\SISTRAN 2026\API_Document_Intelligence\document-processor\.venv`

La raiz del workspace tambien contiene otra `.venv`, pero no corresponde a esta API y no debe usarse para ejecutar pruebas, `uvicorn`, `ruff` o `pytest` de `document-processor`.

La configuracion de VS Code ya apunta al interprete correcto en:

- `.vscode/settings.json`
- `document-processor/.vscode/settings.json`

### 6.4 Despliegue operativo y n8n

Para despliegue Docker en la VM Windows con Docker Desktop:

- ejecutar `docker compose up -d --build` desde `document-processor/`;
- verificar `GET /health` sobre `http://localhost:8000/health`;
- asegurar que el contenedor reciba variables `DP_*` mediante `env_file` o `environment`.

Para integracion con `n8n` desplegado en otro `docker compose` de la misma VM, la forma operativa mas simple es consumir la API mediante:

- `http://host.docker.internal:8000/extract`

El endpoint sigue siendo unico para todos los formatos. Para PDF se puede forzar backend con `x-pdf-backend: rapidocr` o `x-pdf-backend: mistral_azure`. Para `docx`, `xlsx`, `xls` y `csv` no hace falta override porque la API detecta el tipo real del archivo y enruta internamente.

En despliegues donde el backend por defecto sea `mistral_azure` pero se quiera usar tambien `rapidocr` desde `n8n`, conviene activar:

```dotenv
DP_PREWARM_RAPIDOCR_BACKEND=true
```

Con ese flag la API deja inicializado Docling/RapidOCR al arrancar el contenedor y reduce la penalidad del primer request con `x-pdf-backend: rapidocr`.

Los ejemplos exactos de configuracion del nodo `HTTP Request` de `n8n` para PDF por defecto, PDF con override a `rapidocr`, PDF con override a `mistral_azure`, PDF protegido y archivos Office/CSV quedaron documentados en `README.md`, porque alli encajan mejor como guia operativa de despliegue e integracion.

### 6.5 Tiempos observados en Docker

Mediciones recientes sobre la API corriendo en Docker y usando `documentos_ejemplo/prueba rethus 1.pdf`:

- `docker compose up -d --build`: `711.988 s` en la medicion reciente de este entorno Windows + Docker Desktop;
- primer `POST /extract` con `x-pdf-backend: rapidocr` despues del arranque, con prewarm activo: `18.789 s`;
- `POST /extract` con `x-pdf-backend: rapidocr` con backend ya caliente: `14.493 s`;
- `POST /extract` con `x-pdf-backend: mistral_azure`: `3.670 s`.

Referencia de comparacion operativa:

- antes de activar un prewarm real de Docling/RapidOCR, el primer `rapidocr` tras reinicio del contenedor se observo entre `34 s` y `38 s`.

Lectura operativa:

- el tiempo grande de `docker compose up -d --build` corresponde al build de imagen, no al arranque de Uvicorn;
- la imagen actual queda alrededor de `13.7 GB`;
- la copia de `/app/.venv` aporta alrededor de `8.09 GB`;
- la capa de sistema con `libreoffice`, `libmagic1`, `libgl1` y utilidades base aporta alrededor de `776 MB`;
- el resto del tiempo de build se consume principalmente en `uv sync`, dependencias pesadas de Docling/Torch y exportacion/desempaquetado final de la imagen.

## 7. Resultado real sobre PDF escaneado complejo

### 7.1 Documento usado

Se utilizo el archivo real:

- `documentos_ejemplo/prueba rethus 1.pdf`.

Es un PDF escaneado sin capa de texto nativa, por lo que la calidad OCR domina el resultado.

### 7.2 Medicion comparativa

| Backend | Modelo | Tiempo total | Paginas | Texto extraido | Tablas detectadas | Cobertura |
|---|---|---:|---:|---:|---:|---:|
| RapidOCR | local | 28828.35 ms | 3 | 2122 chars | 2 | 100.00% |
| Mistral Azure | mistral-document-ai-2512 | 3136.17 ms | 3 | 2295 chars | 4 | 100.00% |

Esos valores corresponden al benchmark comparativo previo. En la operacion reciente de la API Dockerizada se observaron tiempos mayores para `rapidocr`, especialmente en el primer request tras reinicio del contenedor, por el costo de inicializacion de Docling/RapidOCR en CPU.

### 7.3 Metricas proxy derivadas

| Metrica | Resultado |
|---|---:|
| Reduccion de latencia | 89.12% |
| Aceleracion total | 9.19x |
| Incremento de texto extraido | 8.15% |
| Incremento de tablas detectadas | 100.00% |
| Cobertura de paginas procesadas | 100.00% |

Nota metodologica:

- no existe ground truth etiquetado para este PDF;
- estos porcentajes miden cobertura y rendimiento observados en esta corrida;
- no equivalen a precision OCR cientifica por caracter.

### 7.4 Evaluacion manual de recuperacion de informacion en 20 campos clave

Se compararon 20 campos visibles y funcionalmente relevantes del documento.

| Backend | Campos encontrados | Total campos | Precision funcional proxy |
|---|---:|---:|---:|
| RapidOCR | 7 | 20 | 35.00% |
| Mistral Azure | 20 | 20 | 100.00% |

Ejemplos de campos evaluados:

- `52045135`;
- `SANDRA JOANNA BARRERA LATORRE`;
- `Vigente`;
- `MEDICINA`;
- `ESPECIALIZACION EN GINECOLOGIA Y OBSTETRICIA`;
- `MONIQUIRÁ`;
- `1996-01-02`;
- `1997-01-15`.

Esta tabla no representa precision OCR cientifica por caracter. Resume una checklist manual de campos funcionalmente relevantes del documento real.

Lectura funcional:

- `rapidocr` recupera parte del contenido pero pierde identificacion, nombre completo y parte del bloque SSO;
- `mistral-document-ai-2512` recupera toda la informacion clave evaluada en la checklist manual;
- para este tipo de PDF la mejora es material y suficiente para justificar el backend administrado.

## 8. Validacion ya realizada

### 8.1 Calidad local

- `ruff`: verde;
- `pytest`: verde;
- comparacion PDF real: ejecutada y reportada.

### 8.2 API end-to-end

La API ya fue probada end-to-end sobre Docker en un smoke funcional de 6 casos.

Resultado registrado:

- `cases_total = 6`;
- `cases_passed = 6`;
- `cases_failed = 0`.

Casos cubiertos en esa corrida:

- CSV por `octet-stream`;
- documentos reales `xlsx` y `docx` por multipart;
- PDF protegido sin contrasena;
- PDF protegido con contrasena incorrecta;
- PDF protegido con contrasena correcta;
- rechazo de ZIP no soportado.

Esto confirma que el contrato base de la API fue validado de punta a punta para formatos y escenarios funcionales minimos.

Limite de esta validacion:

- esta corrida no constituye una validacion E2E integral del flujo OCR de PDF escaneado con `mistral_azure`;
- la evidencia de calidad OCR para PDF escaneado proviene del benchmark y la comparacion funcional documentados en la seccion 7 y en `docs/adr/001-spike-results.md`.

## 9. Implicaciones para imagen Docker

La limpieza del stack deja el contenedor alineado con la solucion real:

- se elimina `easyocr` de dependencias Python;
- se elimina `mammoth` de dependencias Python;
- se elimina `tesseract-ocr` de paquetes del sistema;
- se mantiene `libreoffice` como herramienta disponible para una futura ruta de normalizacion `.xls`, aunque esa integracion hoy no esta implementada.

Con esto baja la superficie operativa sin sacrificar cobertura de formatos realmente soportados.

## 10. Por que se eligio este stack

La decision no fue perseguir el OCR mas sofisticado en abstracto, sino el mejor equilibrio entre calidad, portabilidad, costo operativo y gobierno tecnico.

### 10.1 Por que mantener una base local open source

Se mantuvo `rapidocr` como baseline porque:

- corre en CPU;
- no exige GPU local;
- conserva una ruta portable y desplegable sin depender siempre de un proveedor externo;
- encaja bien con Docling y con el contrato canonico ya implementado.

### 10.2 Por que no dejar mas motores locales activos

No se dejan `easyocr` ni Tesseract como opciones activas porque:

- no mejoraron de forma material la cobertura funcional del PDF complejo evaluado;
- incrementaban dependencias, tiempo de build y soporte operativo;
- mantener varias ramas OCR abiertas degradaba claridad tecnica y aumentaba el costo de mantenimiento.

### 10.3 Por que aceptar una excepcion administrada

Se acepto `mistral_azure` como capacidad opcional porque:

- la mejora funcional en el PDF real fue clara;
- sigue encapsulado detras del mismo extractor y del mismo contrato JSON;
- ofrece una ruta administrada validada para casos donde el OCR local no alcanza la calidad requerida.

Importante: la recomendacion operativa es reservarlo para PDFs escaneados complejos, pero la implementacion actual no hace ese filtrado automaticamente. Si se activa `mistral_azure`, el costo administrado aplica a todos los PDF del despliegue.

### 10.4 Implicaciones de licenciamiento y gobierno

La base local del servicio permanece sustentada en componentes open source y en una arquitectura portable. Eso ayuda a reducir dependencia contractual temprana, facilita auditoria tecnica y deja abierta la posibilidad de evolucionar el backend PDF sin redisenar la API.

La ruta Azure/Mistral se deja como excepcion controlada, no como requisito obligatorio de toda la plataforma. En la practica eso significa:

- menor lock-in sobre el flujo completo;
- costo administrado controlable si la operacion decide activar ese backend solo en entornos o despliegues donde compense su uso;
- una base del producto que sigue siendo portable aun si el backend gestionado cambia a futuro.

### 10.5 Alternativas evaluadas o comparables

La siguiente tabla no es una recomendacion legal formal; resume el tipo de apertura, licenciamiento operativo e implicaciones tecnicas que interesan para esta API.

| Opcion | Tipo | Licencia o acceso | Nivel de apertura | Fortalezas potenciales | Implicaciones de uso | Decision en este proyecto |
|---|---|---|---|---|---|---|
| RapidOCR | OCR local | Apache-2.0 | Open source | Ligero, CPU-friendly, integrable con Docling, sin costo marginal por documento | Menor precision funcional en PDF escaneado complejo | Se mantiene como baseline local |
| EasyOCR | OCR local | Apache-2.0 | Open source | Soporta multiples idiomas y puede mejorar algunos casos visuales | Dependencias pesadas, mayor tiempo de ejecucion, no mejoro materialmente el caso real evaluado | Retirado del stack activo |
| Tesseract / Tesseract CLI | OCR local | Apache-2.0 | Open source | Muy conocido, instalable on-prem, sin costo por consumo | Dependencia binaria del sistema, integracion mas fragil, sin mejora material en este caso | Retirado del stack activo |
| PaddleOCR / PP-Structure | OCR local | Apache-2.0 | Open source | Buen desempeño en OCR y estructura de documentos; ecosistema fuerte para tablas y formularios | Integracion mas compleja, mayor superficie tecnica, posible preferencia por entornos con mas recursos y tuning especifico | No adoptado para esta fase |
| Azure AI Document Intelligence | Servicio administrado | Servicio comercial bajo terminos de Azure | No open source | Alto nivel en formularios, tablas y documentos empresariales | Lock-in de proveedor, revision de costos, gobierno de datos y terminos comerciales cloud | Alternativa viable, no elegida como ruta principal |
| AWS Textract | Servicio administrado | Servicio comercial bajo terminos de AWS | No open source | Servicio maduro para OCR y tablas | Lock-in AWS, costos por consumo, gobierno y residencia de datos a revisar | No elegido |
| Google Document AI | Servicio administrado | Servicio comercial bajo terminos de Google Cloud | No open source | Buen rendimiento en documentos complejos y formularios | Lock-in GCP, costos por consumo, implicaciones de privacidad y compliance | No elegido |
| Modelos multimodales generativos cerrados | Servicio administrado | APIs propietarias y terminos del proveedor | No open source | Pueden interpretar documentos complejos con alta flexibilidad | Menor auditabilidad, costo variable, riesgo de respuestas menos deterministas y necesidad de controles adicionales | No elegidos como base de esta API |
| Mistral Document AI via Azure AI Foundry | Servicio administrado | Servicio comercial via Azure AI Foundry | No open source | En la prueba real incremento fuerte de precision funcional y redujo latencia observada | Costo por consumo, lock-in parcial, dependencia de servicio administrado y validacion contractual | Elegido como excepcion administrada para PDF complejo |

### 10.6 Modelo de costos comparado

La comparacion de costos relevante para esta API es estructural, no solo por precio unitario:

- `rapidocr` no cobra por documento; su costo se traslada a CPU, RAM, tiempo de proceso y capacidad de la VM o contenedor.
- `mistral_azure` introduce costo administrado por consumo; cuando esta activo, cualquier PDF del despliegue actual pasa por esa ruta.
- servicios administrados como Azure Document Intelligence, Textract o Document AI tambien mueven el costo desde infraestructura propia hacia cobro por uso y terminos comerciales del proveedor.
- mantener demasiados motores locales tambien tiene costo, aunque no aparezca como tarifa: mayor peso de imagen, mas tiempo de build, mas soporte operativo, mas combinaciones de prueba y mas complejidad documental.

Referencia comercial disponible al momento de esta documentacion:

- en la evidencia adjunta de Azure AI Foundry, el modelo `mistral-document-ai-2505` aparece con precio de `USD 3` por `1,000 paginas`.
- el modelo validado tecnicamente en esta API es `mistral-document-ai-2512`, por lo que esa tarifa debe tratarse como referencia comercial del servicio Mistral Document AI en Azure y confirmarse en el tenant antes de cerrar una estimacion financiera formal.

En este proyecto la conclusion economica fue:

- usar open source local como ruta general para contener costo recurrente y preservar portabilidad;
- usar `mistral_azure` cuando la ganancia de precision compensa el costo por consumo, sabiendo que la API actual no lo restringe automaticamente a PDF escaneado;
- evitar ampliar el stack con librerias adicionales que no demostraron mejora material en la evidencia real.

## 11. Recomendacion operativa

### 11.1 Uso recomendado

- usar `rapidocr` como baseline local y ruta por defecto para despliegues CPU-only;
- usar `mistral_azure` solo cuando operativamente sea aceptable que todos los PDF del despliegue pasen por Azure, por ejemplo en entornos o cargas enfocadas en PDF escaneado complejo donde la recuperacion funcional del contenido sea critica.

Evolucion deseable:

- incorporar deteccion barata de capa de texto o nivel de recuperacion local para introducir un modo `auto`;
- dejar PDF digital en local y enviar solo PDF escaneado o de baja calidad a la ruta administrada.

### 11.2 Escalamiento

Si el volumen de PDF escaneado crece, la siguiente evolucion recomendada es:

1. multiples workers o replicas de API;
2. separar OCR pesado en workers asincronos;
3. cola de trabajos;
4. almacenamiento temporal u objeto para archivos y resultados;
5. metricas por formato y por backend PDF;
6. reglas de enrutamiento por confianza para decidir cuando usar Azure.

## 12. Hardware recomendado

Estas recomendaciones son referenciales y deben interpretarse junto con la evidencia de rendimiento observada en el spike local: aproximadamente `18.5 s` para PDF escaneado en warm run con `rapidocr` y aproximadamente `2.1 s` para PDF digital en warm run en el host de pruebas documentado.

### 12.1 Desarrollo y pruebas

- 4 vCPU;
- 8 a 16 GB RAM;
- SSD 50 a 100 GB.

### 12.2 Produccion moderada CPU-only

- 8 vCPU;
- 32 GB RAM;
- SSD 128 a 256 GB.

Ejemplo:

- `Standard_D8s_v5`.

### 12.3 Produccion con mayor concurrencia

- 16 vCPU;
- 64 GB RAM;
- SSD Premium 256 a 512 GB.

Ejemplo:

- `Standard_D16s_v5`.

### 12.4 Cuando haria falta GPU

Con el stack actual no es obligatoria una GPU porque:

- `rapidocr` + `onnxruntime` ya operan en CPU;
- el OCR de mayor calidad para PDF complejo puede descargarse a Azure.

La GPU solo se volveria relevante si se decide autohospedar un modelo visual pesado o si el OCR avanzado se quiere volver a ejecutar dentro de la misma VM de la API.

## 13. Conclusiones

La solucion queda alineada a una arquitectura pragmatica:

- determinista por formato;
- portable en su base local;
- con contrato JSON canonico;
- con una capacidad administrada validada para los casos donde la base open source mostro mejora material, aunque el enrutamiento selectivo por tipo de PDF aun no esta automatizado.

El trabajo pendiente importante ya no es seguir comparando motores OCR, sino endurecer reglas de enrutamiento, observabilidad y escalado, en especial si se quiere que solo los PDF escaneados complejos consuman la ruta administrada.
