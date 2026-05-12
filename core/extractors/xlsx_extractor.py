from __future__ import annotations

from pathlib import Path
import os
import tempfile
from typing import Any

from openpyxl import load_workbook

from core.extractors.base import BaseExtractor


class XlsxExtractor(BaseExtractor):
    def _json_safe(self, value: Any) -> Any:
        if value is None or isinstance(value, (str, int, float, bool)):
            return value

        if isinstance(value, (list, tuple)):
            return [self._json_safe(v) for v in value]

        if isinstance(value, dict):
            return {str(k): self._json_safe(v) for k, v in value.items()}

        try:
            return str(value)
        except Exception:
            return value.__class__.__name__

    def _anchor_to_text(self, anchor: Any) -> str | None:
        if anchor is None:
            return None

        marker = getattr(anchor, "_from", None)
        if marker is not None:
            row = getattr(marker, "row", None)
            col = getattr(marker, "col", None)
            if row is not None and col is not None:
                # openpyxl markers are zero-based; expose user-facing 1-based coordinates.
                return f"R{int(row) + 1}C{int(col) + 1}"

        cell = getattr(anchor, "cell", None)
        if cell:
            return str(cell)

        coord = getattr(anchor, "coord", None)
        if coord:
            return str(coord)

        try:
            return str(anchor)
        except Exception:
            return anchor.__class__.__name__

    def _chart_title(self, chart: Any) -> str | None:
        title = getattr(chart, "title", None)
        if title is None:
            return None

        title_text = getattr(title, "tx", None)
        if title_text is not None:
            rich = getattr(title_text, "rich", None)
            if rich is not None:
                paragraphs = getattr(rich, "p", None) or []
                parts: list[str] = []
                for paragraph in paragraphs:
                    runs = getattr(paragraph, "r", None) or []
                    for run in runs:
                        run_text = getattr(run, "t", None)
                        if run_text:
                            parts.append(str(run_text))
                if parts:
                    return "".join(parts)

        try:
            return str(title)
        except Exception:
            return None

    def _extract_chart_metadata(self, ws: Any) -> list[dict[str, Any]]:
        charts = []
        for idx, chart in enumerate(getattr(ws, "_charts", []) or []):
            charts.append(
                {
                    "index": idx,
                    "chart_type": chart.__class__.__name__,
                    "title": self._chart_title(chart),
                    "anchor": self._anchor_to_text(getattr(chart, "anchor", None)),
                }
            )
        return charts

    def _extract_image_metadata(self, ws: Any) -> list[dict[str, Any]]:
        images = []
        for idx, image in enumerate(getattr(ws, "_images", []) or []):
            images.append(
                {
                    "index": idx,
                    "width": int(getattr(image, "width", 0) or 0),
                    "height": int(getattr(image, "height", 0) or 0),
                    "anchor": self._anchor_to_text(getattr(image, "anchor", None)),
                }
            )
        return images

    def _extract_pivot_metadata(self, ws: Any) -> list[dict[str, Any]]:
        pivots = []
        for idx, pivot in enumerate(getattr(ws, "_pivots", []) or []):
            pivots.append(
                {
                    "index": idx,
                    "name": getattr(pivot, "name", None),
                    "cache_id": getattr(pivot, "cacheId", None),
                }
            )
        return pivots

    def extract(self, path: str, options: dict | None = None) -> dict:
        del options
        file_path = Path(path)
        is_xlsm = file_path.suffix.lower() == ".xlsm"

        wb_formula = load_workbook(
            file_path,
            data_only=False,
            keep_links=True,
            rich_text=True,
            keep_vba=is_xlsm,
            read_only=False,
        )
        wb_values = load_workbook(
            file_path,
            data_only=True,
            keep_links=True,
            rich_text=True,
            keep_vba=is_xlsm,
            read_only=False,
        )

        sheets: list[dict[str, Any]] = []
        total_comments = 0
        total_hyperlinks = 0
        total_tables = 0
        total_formulas = 0
        total_charts = 0
        total_images = 0
        total_pivots = 0

        for sheet_index, (ws_formula, ws_values) in enumerate(
            zip(wb_formula.worksheets, wb_values.worksheets)
        ):
            sheet_cells: list[dict[str, Any]] = []

            for row_formula, row_values in zip(ws_formula.iter_rows(), ws_values.iter_rows()):
                for cell_formula, cell_values in zip(row_formula, row_values):
                    if cell_formula.value is None and cell_formula.comment is None:
                        continue

                    formula_text = None
                    if isinstance(cell_formula.value, str) and cell_formula.value.startswith("="):
                        formula_text = cell_formula.value
                        total_formulas += 1

                    comment_text = None
                    if cell_formula.comment is not None:
                        comment_text = cell_formula.comment.text
                        total_comments += 1

                    hyperlink = None
                    if cell_formula.hyperlink is not None:
                        hyperlink = cell_formula.hyperlink.target
                        total_hyperlinks += 1

                    col_letter = cell_formula.column_letter
                    row_hidden = bool(ws_formula.row_dimensions[cell_formula.row].hidden)
                    col_hidden = bool(ws_formula.column_dimensions[col_letter].hidden)

                    sheet_cells.append(
                        {
                            "address": cell_formula.coordinate,
                            "row": cell_formula.row,
                            "col": cell_formula.column,
                            "value": self._json_safe(cell_formula.value),
                            "formula_text": formula_text,
                            "cached_value": self._json_safe(cell_values.value) if formula_text else None,
                            "calculation_source": "file_cache" if formula_text else None,
                            "calculation_warning": None,
                            "number_format": cell_formula.number_format,
                            "comment": comment_text,
                            "hyperlink": hyperlink,
                            "rich_text": None,
                            "is_hidden": row_hidden or col_hidden,
                        }
                    )

            named_tables = []
            for table in ws_formula.tables.values():
                total_tables += 1
                named_tables.append(
                    {
                        "name": table.displayName,
                        "ref": table.ref,
                    }
                )

            charts = self._extract_chart_metadata(ws_formula)
            images = self._extract_image_metadata(ws_formula)
            pivots = self._extract_pivot_metadata(ws_formula)

            total_charts += len(charts)
            total_images += len(images)
            total_pivots += len(pivots)

            sheets.append(
                {
                    "name": ws_formula.title,
                    "index": sheet_index,
                    "state": ws_formula.sheet_state,
                    "merged_ranges": [str(r) for r in ws_formula.merged_cells.ranges],
                    "cells": sheet_cells,
                    "named_tables": named_tables,
                    "charts": charts,
                    "images": images,
                    "pivots": pivots,
                }
            )

        workbook_properties = {
            "title": wb_formula.properties.title,
            "subject": wb_formula.properties.subject,
            "creator": wb_formula.properties.creator,
            "description": wb_formula.properties.description,
            "keywords": wb_formula.properties.keywords,
            "category": wb_formula.properties.category,
            "created": wb_formula.properties.created.isoformat() if wb_formula.properties.created else None,
            "modified": wb_formula.properties.modified.isoformat() if wb_formula.properties.modified else None,
        }

        return {
            "raw": {
                "sheets": sheets,
                "workbook_properties": workbook_properties,
            },
            "normalized": {
                "full_text": "\n".join(s["name"] for s in sheets),
                "tables": [],
            },
            "summary": {
                "sheets": len(sheets),
                "cells": sum(len(s["cells"]) for s in sheets),
                "named_tables": total_tables,
                "detected_comments": total_comments,
                "detected_hyperlinks": total_hyperlinks,
                "detected_charts": total_charts,
                "detected_images": total_images,
                "detected_pivots": total_pivots,
                "has_formulas": total_formulas > 0,
                "has_vba": is_xlsm and bool(getattr(wb_formula, "vba_archive", None)),
            },
        }

    def extract_bytes(self, content: bytes, filename: str = "upload.xlsx") -> dict:
        suffix = Path(filename).suffix or ".xlsx"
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
