from __future__ import annotations

from pathlib import Path
import os
import tempfile
from typing import Any

from docx import Document
from docx2python import docx2python

from core.extractors.base import BaseExtractor


def _flatten_text(values: Any) -> list[str]:
    flat: list[str] = []
    if isinstance(values, str):
        text = values.strip()
        if text:
            flat.append(text)
        return flat
    if isinstance(values, (list, tuple)):
        for item in values:
            flat.extend(_flatten_text(item))
    return flat


class DocxExtractor(BaseExtractor):
    def extract(self, path: str, options: dict | None = None) -> dict:
        del options
        with docx2python(path) as parsed:
            section_blocks = []
            for section_index, section_content in enumerate(parsed.body):
                section_blocks.append(
                    {
                        "index": section_index,
                        "blocks": _flatten_text(section_content),
                    }
                )

            footnotes = _flatten_text(parsed.footnotes)
            endnotes = _flatten_text(parsed.endnotes)
            comments = _flatten_text(parsed.comments)

        doc = Document(path)

        paragraphs: list[dict[str, Any]] = []
        blocks: list[dict[str, Any]] = []
        for index, paragraph in enumerate(doc.paragraphs):
            text = paragraph.text.strip()
            if not text:
                continue
            paragraph_payload = {
                "index": index,
                "text": text,
                "style": paragraph.style.name if paragraph.style else None,
            }
            paragraphs.append(paragraph_payload)
            blocks.append({"type": "paragraph", **paragraph_payload})

        tables: list[dict[str, Any]] = []
        for table_index, table in enumerate(doc.tables):
            rows: list[list[str]] = []
            for row in table.rows:
                rows.append([cell.text.strip() for cell in row.cells])
            tables.append(
                {
                    "index": table_index,
                    "rows": rows,
                }
            )
            blocks.append(
                {
                    "type": "table",
                    "index": table_index,
                    "rows": len(rows),
                    "columns": len(rows[0]) if rows else 0,
                }
            )

        headers: list[str] = []
        footers: list[str] = []
        for section in doc.sections:
            headers.extend([p.text.strip() for p in section.header.paragraphs if p.text.strip()])
            footers.extend([p.text.strip() for p in section.footer.paragraphs if p.text.strip()])

        hyperlinks: list[str] = []
        for rel in doc.part.rels.values():
            if rel.reltype.endswith("/hyperlink") and rel.target_ref:
                hyperlinks.append(str(rel.target_ref))

        images: list[dict[str, Any]] = []
        for idx, shape in enumerate(doc.inline_shapes):
            images.append(
                {
                    "index": idx,
                    "width": int(shape.width) if shape.width is not None else None,
                    "height": int(shape.height) if shape.height is not None else None,
                }
            )

        doc_properties = {
            "title": doc.core_properties.title,
            "subject": doc.core_properties.subject,
            "author": doc.core_properties.author,
            "category": doc.core_properties.category,
            "created": doc.core_properties.created.isoformat() if doc.core_properties.created else None,
            "modified": doc.core_properties.modified.isoformat() if doc.core_properties.modified else None,
        }

        full_text_parts = [p["text"] for p in paragraphs]
        for table in tables:
            for row in table["rows"]:
                joined = " | ".join(cell for cell in row if cell)
                if joined:
                    full_text_parts.append(joined)

        return {
            "raw": {
                "sections": section_blocks,
                "blocks": blocks,
                "paragraphs": paragraphs,
                "tables": tables,
                "headers": headers,
                "footers": footers,
                "footnotes": footnotes,
                "endnotes": endnotes,
                "comments": comments,
                "hyperlinks": hyperlinks,
                "images": images,
                "document_properties": doc_properties,
            },
            "normalized": {
                "full_text": "\n".join(full_text_parts),
                "tables": [
                    {
                        "table_id": f"docx_table_{table['index']}",
                        "headers": table["rows"][0] if table["rows"] else [],
                        "rows": table["rows"][1:] if len(table["rows"]) > 1 else [],
                    }
                    for table in tables
                ],
            },
            "summary": {
                "sections": len(section_blocks),
                "paragraphs": len(paragraphs),
                "tables": len(tables),
                "headers": len(headers),
                "footers": len(footers),
                "footnotes": len(footnotes),
                "endnotes": len(endnotes),
                "comments": len(comments),
                "hyperlinks": len(hyperlinks),
                "images": len(images),
            },
        }

    def extract_bytes(self, content: bytes, filename: str = "upload.docx") -> dict:
        suffix = Path(filename).suffix or ".docx"
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(content)
            return self.extract(tmp_path)
        finally:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
