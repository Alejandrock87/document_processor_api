from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
from typing import Any

from python_calamine import CalamineWorkbook
import xlrd

from core.extractors.base import BaseExtractor
from core.extractors.xlsx_extractor import XlsxExtractor


class XlsExtractor(BaseExtractor):
    def __init__(self) -> None:
        self.xlsx_extractor = XlsxExtractor()

    def extract(self, path: str, options: dict | None = None) -> dict:
        del options
        warnings: list[str] = []
        fallbacks_applied: list[str] = []
        transformations_applied: list[str] = []
        loss_flags: list[str] = []

        try:
            return self._extract_native(path, warnings, fallbacks_applied, transformations_applied, loss_flags)
        except Exception:
            warnings.append("calamine_failed")
            fallbacks_applied.append("xlrd")
            return self._extract_with_xlrd(
                path,
                warnings,
                fallbacks_applied,
                transformations_applied,
                loss_flags,
            )

    def _extract_native(
        self,
        path: str,
        warnings: list[str],
        fallbacks_applied: list[str],
        transformations_applied: list[str],
        loss_flags: list[str],
    ) -> dict:
        wb = CalamineWorkbook.from_path(path)
        sheets: list[dict[str, Any]] = []
        total_cells = 0

        for idx, sheet_name in enumerate(wb.sheet_names):
            ws = wb.get_sheet_by_name(sheet_name)
            rows = ws.to_python()
            merged_ranges = [str(r) for r in ws.merged_cell_ranges]
            total_cells += sum(len(r) for r in rows)
            sheets.append(
                {
                    "name": sheet_name,
                    "index": idx,
                    "state": "visible",
                    "merged_ranges": merged_ranges,
                    "rows": rows,
                    "cells": [],
                    "named_tables": [],
                    "charts": [],
                    "images": [],
                    "pivots": [],
                }
            )

        return {
            "raw": {
                "sheets": sheets,
                "workbook_properties": {},
            },
            "normalized": {
                "full_text": "\n".join(s["name"] for s in sheets),
                "tables": [],
            },
            "summary": {
                "sheets": len(sheets),
                "cells": total_cells,
                "has_formulas": False,
                "source": "calamine",
                "warnings": warnings,
                "fallbacks_applied": fallbacks_applied,
                "transformations_applied": transformations_applied,
                "loss_flags": loss_flags,
            },
        }

    def _extract_with_xlrd(
        self,
        path: str,
        warnings: list[str],
        fallbacks_applied: list[str],
        transformations_applied: list[str],
        loss_flags: list[str],
    ) -> dict:
        normalized = self._extract_normalized_with_libreoffice(path)
        if normalized is not None:
            transformations_applied.append("xls_to_xlsx_libreoffice")
            fallbacks_applied.append("libreoffice_normalization")
            warnings.append("xls_normalized_to_xlsx")
            loss_flags.append("conversion_may_alter_format")

            normalized_summary = normalized.setdefault("summary", {})
            normalized_summary["source"] = "libreoffice_openpyxl"
            normalized_summary["warnings"] = warnings
            normalized_summary["fallbacks_applied"] = fallbacks_applied
            normalized_summary["transformations_applied"] = transformations_applied
            normalized_summary["loss_flags"] = loss_flags
            return normalized

        book = xlrd.open_workbook(path, formatting_info=False)
        sheets: list[dict[str, Any]] = []
        total_cells = 0

        for idx, sheet_name in enumerate(book.sheet_names()):
            sh = book.sheet_by_name(sheet_name)
            rows = []
            for r in range(sh.nrows):
                row_values = [sh.cell_value(r, c) for c in range(sh.ncols)]
                rows.append(row_values)
                total_cells += len(row_values)

            sheets.append(
                {
                    "name": sheet_name,
                    "index": idx,
                    "state": "visible",
                    "merged_ranges": [],
                    "rows": rows,
                    "cells": [],
                    "named_tables": [],
                    "charts": [],
                    "images": [],
                    "pivots": [],
                }
            )

        return {
            "raw": {
                "sheets": sheets,
                "workbook_properties": {},
            },
            "normalized": {
                "full_text": "\n".join(s["name"] for s in sheets),
                "tables": [],
            },
            "summary": {
                "sheets": len(sheets),
                "cells": total_cells,
                "has_formulas": False,
                "source": "xlrd",
                "warnings": warnings,
                "fallbacks_applied": fallbacks_applied,
                "transformations_applied": transformations_applied,
                "loss_flags": loss_flags + ["xlrd_limited_fidelity"],
            },
        }

    def _extract_normalized_with_libreoffice(self, path: str) -> dict[str, Any] | None:
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            return None

        with tempfile.TemporaryDirectory() as tmp_dir:
            proc = subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--convert-to",
                    "xlsx",
                    "--outdir",
                    tmp_dir,
                    path,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            converted = Path(tmp_dir) / (Path(path).stem + ".xlsx")
            if proc.returncode == 0 and converted.exists():
                return self.xlsx_extractor.extract(str(converted))
            return None

    def extract_bytes(self, content: bytes, filename: str = "upload.xls") -> dict:
        suffix = Path(filename).suffix or ".xls"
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
