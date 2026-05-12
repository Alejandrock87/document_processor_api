from __future__ import annotations

import io
import json
from pathlib import Path

from docx import Document
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.worksheet.table import Table, TableStyleInfo
import xlwt

from core.extractors.csv_extractor import CsvExtractor
from core.extractors.docx_extractor import DocxExtractor
from core.extractors.pdf_extractor import PdfExtractor
from core.extractors.xlsx_extractor import XlsxExtractor
from core.extractors.xls_extractor import XlsExtractor

GOLDEN_DIR = Path(__file__).parent / "golden"


def _load_golden(name: str) -> dict:
    return json.loads((GOLDEN_DIR / name).read_text(encoding="utf-8"))


def _build_docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Reporte", level=1)
    document.add_paragraph("Linea uno")

    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "campo"
    table.cell(0, 1).text = "valor"
    table.cell(1, 0).text = "id"
    table.cell(1, 1).text = "123"

    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _build_xls_bytes() -> bytes:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Ventas")
    ws.write(0, 0, "Producto")
    ws.write(0, 1, "Cantidad")
    ws.write(1, 0, "Cable")
    ws.write(1, 1, 2)
    ws.write(2, 0, "Total")
    ws.write(2, 1, xlwt.Formula("B2*10"))
    ws.write_merge(4, 4, 0, 1, "Resumen")

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _build_xlsx_family_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ventas"

    ws["A1"] = "Producto"
    ws["B1"] = "Cantidad"
    ws["C1"] = "Precio"
    ws["D1"] = "Total"

    ws["A2"] = "Cable"
    ws["B2"] = 2
    ws["C2"] = 50
    ws["C2"].number_format = "#,##0.00"
    ws["D2"] = "=B2*C2"

    ws["A2"].comment = Comment("Fila validada", "qa")
    ws["A2"].hyperlink = "https://example.com/cable"
    ws.merge_cells("A4:B4")

    table = Table(displayName="SalesTable", ref="A1:D2")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _normalize_xlsx_result(payload: dict) -> dict:
    props = payload.get("raw", {}).get("workbook_properties")
    if isinstance(props, dict):
        props["created"] = None
        props["modified"] = None
    return payload


def _normalize_csv_result(payload: dict) -> dict:
    rows = payload.get("raw", {}).get("table", {}).get("rows")
    if isinstance(rows, list):
        payload["raw"]["table"]["rows"] = [list(r) if isinstance(r, tuple) else r for r in rows]
    return payload


class _FakeDoc:
    pages = [object(), object()]

    class _Table:
        def export_to_markdown(self) -> str:
            return "| a | b |"

    tables = [_Table()]

    def export_to_markdown(self) -> str:
        return "Page 1 text\\nPage 2 text"


class _FakeResult:
    document = _FakeDoc()


class _FakeConverter:
    def convert(self, path: str) -> _FakeResult:
        assert path.endswith(".pdf")
        return _FakeResult()


def test_docx_matches_golden_baseline() -> None:
    result = DocxExtractor().extract_bytes(_build_docx_bytes(), filename="sample.docx")
    assert result == _load_golden("docx_synthetic_golden.json")


def test_pdf_matches_golden_baseline() -> None:
    result = PdfExtractor().extract_bytes(
        content=b"%PDF-1.4\\n%mock\\n",
        filename="sample.pdf",
        converter=_FakeConverter(),
        ocr_engine="rapidocr",
    )
    assert result == _load_golden("pdf_fake_golden.json")


def test_xls_matches_golden_baseline_for_active_route() -> None:
    result = XlsExtractor().extract_bytes(_build_xls_bytes(), filename="sample.xls")
    source = result.get("summary", {}).get("source")

    if source == "calamine":
        expected = _load_golden("xls_synthetic_calamine_golden.json")
    elif source == "xlrd":
        expected = _load_golden("xls_synthetic_xlrd_golden.json")
    else:
        raise AssertionError(f"Unsupported XLS source for golden compare: {source}")

    assert result == expected


def test_csv_matches_golden_baseline() -> None:
    result = CsvExtractor().extract_bytes(
        b"id,name,total\n1,Ana,100\n2,Luis,200\n",
        filename="sample.csv",
    )
    assert _normalize_csv_result(result) == _load_golden("csv_synthetic_golden.json")


def test_xlsx_matches_golden_baseline() -> None:
    result = XlsxExtractor().extract_bytes(_build_xlsx_family_bytes(), filename="sample.xlsx")
    assert _normalize_xlsx_result(result) == _load_golden("xlsx_synthetic_golden.json")


def test_xlsm_matches_golden_baseline() -> None:
    result = XlsxExtractor().extract_bytes(_build_xlsx_family_bytes(), filename="sample.xlsm")
    assert _normalize_xlsx_result(result) == _load_golden("xlsm_synthetic_golden.json")
