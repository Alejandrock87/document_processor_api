from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    RapidOcrOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption


def _build_image_only_pdf(pdf_path: Path) -> None:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        image_path = Path(tmp.name)

    try:
        Image.new("RGB", (800, 1100), color=(255, 255, 255)).save(image_path)

        c = canvas.Canvas(str(pdf_path), pagesize=letter)
        c.drawImage(str(image_path), 30, 80, width=550, height=700)
        c.save()
    finally:
        try:
            os.unlink(image_path)
        except FileNotFoundError:
            pass


def run() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        sample_pdf = tmp_path / "preload_ocr_sample.pdf"
        _build_image_only_pdf(sample_pdf)

        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = True
        pipeline_options.ocr_options = RapidOcrOptions()
        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
            }
        )
        converter.convert(str(sample_pdf))

    print({"status": "ok", "step": "ocr_preload", "backend": "rapidocr"})


if __name__ == "__main__":
    run()
