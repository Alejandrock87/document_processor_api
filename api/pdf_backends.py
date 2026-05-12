from __future__ import annotations

import logging
import os
from pathlib import Path
import tempfile
from typing import Any

from fastapi import FastAPI

from api.config import Settings
from core.services.mistral_azure_ocr import MistralAzureOcrClient

logger = logging.getLogger(__name__)

SUPPORTED_PDF_BACKENDS = {"rapidocr", "mistral_azure"}


def normalize_pdf_backend(default_ocr_backend: str) -> str:
    backend = default_ocr_backend.lower().strip()
    if backend in SUPPORTED_PDF_BACKENDS:
        return backend
    logger.warning("Unsupported OCR backend '%s'; falling back to rapidocr", default_ocr_backend)
    return "rapidocr"


def uses_docling_backend(default_ocr_backend: str) -> bool:
    return normalize_pdf_backend(default_ocr_backend) != "mistral_azure"


def build_mistral_azure_client(settings: Settings) -> MistralAzureOcrClient:
    return MistralAzureOcrClient(
        endpoint=settings.mistral_azure_endpoint or "",
        api_key=settings.mistral_azure_api_key or "",
        model=settings.mistral_azure_model or "",
        api_version=settings.mistral_azure_api_version,
        timeout_seconds=settings.mistral_azure_timeout_seconds,
        table_format=settings.mistral_azure_table_format,
        include_image_base64=settings.mistral_azure_include_image_base64,
        extract_header=settings.mistral_azure_extract_header,
        extract_footer=settings.mistral_azure_extract_footer,
    )


def build_docling_converter(default_ocr_backend: str):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        RapidOcrOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = True

    normalize_pdf_backend(default_ocr_backend)
    pipeline_options.ocr_options = RapidOcrOptions()

    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )


def warm_docling_converter(converter: Any) -> None:
    from PIL import Image
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        image_path = tmp_path / "warmup.png"
        sample_pdf = tmp_path / "warmup.pdf"

        Image.new("RGB", (800, 1100), color=(255, 255, 255)).save(image_path)

        try:
            pdf = canvas.Canvas(str(sample_pdf), pagesize=letter)
            pdf.drawImage(str(image_path), 30, 80, width=550, height=700)
            pdf.save()
            converter.convert(str(sample_pdf))
        finally:
            try:
                os.unlink(image_path)
            except FileNotFoundError:
                pass


def resolve_pdf_backend_override(requested_backend: str | None, default_backend: str) -> str:
    if requested_backend is None:
        return normalize_pdf_backend(default_backend)
    return normalize_pdf_backend(requested_backend)


def ensure_docling_converter(app: FastAPI, settings: Settings) -> Any:
    converter = getattr(app.state, "docling_converter", None)
    if converter is not None:
        return converter
    converter = build_docling_converter(settings.default_ocr_backend)
    app.state.docling_converter = converter
    app.state.docling_ready = True
    app.state.docling_warmup_error = None
    return converter


def ensure_mistral_azure_client(app: FastAPI, settings: Settings) -> Any:
    client = getattr(app.state, "mistral_azure_client", None)
    if client is not None:
        return client
    client = build_mistral_azure_client(settings)
    app.state.mistral_azure_client = client
    app.state.mistral_azure_ready = True
    app.state.mistral_azure_error = None
    return client


def resolve_pdf_backend_dependencies(
    app: FastAPI,
    settings: Settings,
    requested_backend: str | None,
) -> tuple[str, Any | None, Any | None]:
    backend = resolve_pdf_backend_override(requested_backend, settings.default_ocr_backend)
    if backend == "mistral_azure":
        return backend, None, ensure_mistral_azure_client(app, settings)
    return backend, ensure_docling_converter(app, settings), None