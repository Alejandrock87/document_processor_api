from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from api.config import get_settings
from api.pdf_backends import (
    build_docling_converter,
    build_mistral_azure_client,
    normalize_pdf_backend,
    warm_docling_converter,
    uses_docling_backend,
)
from api.routes.extract import router as extract_router
from api.routes.health import router as health_router
from core.services.mistral_azure_ocr import MistralAzureConfigError
from core.sniffers.binary_sniffer import is_libmagic_available
from core.utils.logging import setup_logging

setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.default_ocr_backend = normalize_pdf_backend(settings.default_ocr_backend)

    # In Docker/prod we require libmagic for strong MIME sniffing.
    libmagic_ok = is_libmagic_available()

    if settings.require_libmagic and not libmagic_ok:
        raise RuntimeError("DP_REQUIRE_LIBMAGIC=true but libmagic is unavailable")

    app.state.settings = settings
    app.state.libmagic_available = libmagic_ok

    app.state.docling_ready = False
    app.state.docling_converter = None
    app.state.docling_warmup_error = None
    app.state.mistral_azure_client = None
    app.state.mistral_azure_ready = False
    app.state.mistral_azure_error = None

    if uses_docling_backend(settings.default_ocr_backend) or settings.prewarm_rapidocr_backend:
        try:
            app.state.docling_converter = build_docling_converter("rapidocr")
            warm_docling_converter(app.state.docling_converter)
            app.state.docling_ready = True
        except Exception as exc:  # pragma: no cover - environment dependent
            app.state.docling_warmup_error = str(exc)
            logger.warning("Docling warm-up failed: %s", exc)

    if not uses_docling_backend(settings.default_ocr_backend):
        try:
            app.state.mistral_azure_client = build_mistral_azure_client(settings)
            app.state.mistral_azure_ready = True
        except MistralAzureConfigError as exc:
            app.state.mistral_azure_error = str(exc)
            logger.warning("Mistral Azure config invalid: %s", exc)
        except Exception as exc:  # pragma: no cover - environment dependent
            app.state.mistral_azure_error = str(exc)
            logger.warning("Mistral Azure initialization failed: %s", exc)

    yield


app = FastAPI(title="Document Processor API", version="0.1.0", lifespan=lifespan)
app.include_router(health_router)
app.include_router(extract_router)
