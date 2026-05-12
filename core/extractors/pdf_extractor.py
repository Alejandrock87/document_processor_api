from __future__ import annotations

from pathlib import Path
import os
import tempfile
from typing import Any

from pypdf import PdfReader

from core.extractors.base import BaseExtractor


class PdfExtractor(BaseExtractor):
    def __init__(self) -> None:
        self._fallback_converter: Any | None = None

    def _get_converter(self):
        if self._fallback_converter is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_ocr = True
            pipeline_options.ocr_options = RapidOcrOptions()

            self._fallback_converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
                }
            )
        return self._fallback_converter

    def _safe_markdown(self, doc: Any) -> str:
        if hasattr(doc, "export_to_markdown"):
            return str(doc.export_to_markdown())
        if hasattr(doc, "export_to_text"):
            return str(doc.export_to_text())
        return ""

    def _extract_embedded_images(self, path: str) -> list[dict[str, int]]:
        try:
            reader = PdfReader(path)
        except Exception:
            return []

        images: list[dict[str, int]] = []
        for page_index, page in enumerate(reader.pages, start=1):
            resources = page.get("/Resources", {})
            xobjects = resources.get("/XObject", {})
            image_count = 0

            for obj in xobjects.values():
                try:
                    target = obj.get_object()
                    if str(target.get("/Subtype")) == "/Image":
                        image_count += 1
                except Exception:
                    continue

            if image_count:
                images.append({"page": page_index, "count": image_count})

        return images

    def _extract_from_mistral(self, path: str, mistral_client: Any, ocr_engine: str) -> dict[str, Any]:
        response = mistral_client.process_pdf_file(path)
        pages = list(response.get("pages") or [])

        raw_pages: list[dict[str, Any]] = []
        raw_blocks: list[dict[str, Any]] = []
        raw_tables: list[dict[str, Any]] = []
        raw_images: list[dict[str, Any]] = []
        page_texts: list[str] = []

        for page in pages:
            source_index = int(page.get("index", len(raw_pages)))
            markdown = str(page.get("markdown") or "")
            page_texts.append(markdown)

            raw_pages.append(
                {
                    "index": len(raw_pages) + 1,
                    "source_index": source_index,
                    "dimensions": page.get("dimensions"),
                    "header": page.get("header"),
                    "footer": page.get("footer"),
                    "hyperlinks": list(page.get("hyperlinks") or []),
                }
            )

            for line in markdown.splitlines():
                text = line.strip()
                if not text or text == "<!-- image -->":
                    continue
                if text.startswith("|"):
                    continue
                raw_blocks.append(
                    {
                        "index": len(raw_blocks),
                        "page": len(raw_pages),
                        "source_page_index": source_index,
                        "text": text,
                    }
                )

            for table in list(page.get("tables") or []):
                table_content = str(table.get("content") or "")
                if not table_content.strip():
                    continue
                table_format = str(table.get("format") or "markdown")
                raw_tables.append(
                    {
                        "index": len(raw_tables),
                        "page": len(raw_pages),
                        "source_page_index": source_index,
                        "table_id": table.get("id"),
                        "format": table_format,
                        "text_preview": table_content[:1000],
                    }
                )

            for image in list(page.get("images") or []):
                raw_images.append(
                    {
                        "page": len(raw_pages),
                        "source_page_index": source_index,
                        "image_id": image.get("id"),
                        "top_left_x": image.get("top_left_x"),
                        "top_left_y": image.get("top_left_y"),
                        "bottom_right_x": image.get("bottom_right_x"),
                        "bottom_right_y": image.get("bottom_right_y"),
                        "image_annotation": image.get("image_annotation"),
                    }
                )

        full_text = "\n\n".join(text for text in page_texts if text)
        normalized_tables: list[dict[str, Any]] = []
        for table in raw_tables:
            normalized_table = {
                "index": table["index"],
                "page": table["page"],
                "source_page_index": table["source_page_index"],
                "format": table["format"],
            }
            if table["format"] == "html":
                normalized_table["html"] = table["text_preview"]
            else:
                normalized_table["markdown"] = table["text_preview"]
            normalized_tables.append(normalized_table)

        usage_info = response.get("usage_info") or {}
        return {
            "raw": {
                "pages": raw_pages,
                "blocks": raw_blocks,
                "tables": raw_tables,
                "images": raw_images,
            },
            "normalized": {
                "full_text": full_text,
                "tables": normalized_tables,
            },
            "summary": {
                "pages": len(raw_pages),
                "detected_tables": len(raw_tables),
                "detected_images": len(raw_images),
                "text_chars": len(full_text),
                "ocr": {
                    "used": True,
                    "engine": ocr_engine,
                    "model_version": response.get("model"),
                    "pages_processed": usage_info.get("pages_processed"),
                    "provider": "azure_mistral",
                },
            },
        }

    def extract(self, path: str, options: dict | None = None) -> dict:
        options = options or {}
        mistral_client = options.get("mistral_client")
        ocr_engine = str(options.get("ocr_engine") or "rapidocr")
        if mistral_client is not None:
            return self._extract_from_mistral(path, mistral_client, ocr_engine)
        if ocr_engine == "mistral_azure":
            raise RuntimeError("missing_mistral_azure_client")
        converter = options.get("converter") or self._get_converter()
        convert_fn = getattr(converter, "convert", None)
        if not callable(convert_fn):
            raise RuntimeError("invalid_pdf_converter")
        result = convert_fn(path)
        doc = result.document

        markdown = self._safe_markdown(doc)
        page_count = len(getattr(doc, "pages", []) or [])
        table_items = list(getattr(doc, "tables", []) or [])

        raw_tables: list[dict[str, Any]] = []
        for source_index, table in enumerate(table_items):
            if hasattr(table, "export_to_markdown"):
                table_preview = str(table.export_to_markdown())
            else:
                table_preview = str(table)
            if not table_preview.strip():
                continue
            raw_tables.append(
                {
                    "index": len(raw_tables),
                    "source_index": source_index,
                    "text_preview": table_preview[:1000],
                }
            )

        # Build lightweight text blocks from markdown body lines.
        raw_blocks: list[dict[str, Any]] = []
        for line in markdown.splitlines():
            text = line.strip()
            if not text or text == "<!-- image -->":
                continue
            if text.startswith("|"):
                continue
            raw_blocks.append({"index": len(raw_blocks), "text": text})

        normalized_tables: list[dict[str, Any]] = []
        for table in raw_tables:
            normalized_tables.append(
                {
                    "index": table["index"],
                    "source_index": table["source_index"],
                    "markdown": table["text_preview"],
                }
            )

        raw_images = self._extract_embedded_images(path)

        return {
            "raw": {
                "pages": [{"index": i + 1} for i in range(page_count)],
                "blocks": raw_blocks,
                "tables": raw_tables,
                "images": raw_images,
            },
            "normalized": {
                "full_text": markdown,
                "tables": normalized_tables,
            },
            "summary": {
                "pages": page_count,
                "detected_tables": len(raw_tables),
                "detected_images": sum(item["count"] for item in raw_images),
                "text_chars": len(markdown),
                "ocr": {
                    "used": True,
                    "engine": ocr_engine,
                    "model_version": None,
                },
            },
        }

    def extract_bytes(
        self,
        content: bytes,
        filename: str = "upload.pdf",
        converter: Any | None = None,
        mistral_client: Any | None = None,
        ocr_engine: str | None = None,
    ) -> dict:
        suffix = Path(filename).suffix or ".pdf"
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(content)
            options: dict[str, Any] | None = {}
            if converter is not None:
                options["converter"] = converter
            if mistral_client is not None:
                options["mistral_client"] = mistral_client
            if ocr_engine:
                options["ocr_engine"] = ocr_engine
            if not options:
                options = None
            return self.extract(tmp_path, options=options)
        finally:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
