from __future__ import annotations

import io
import json
from pathlib import Path
from time import perf_counter
import tracemalloc
from typing import Any
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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

GOLDEN_DIR = ROOT / "tests" / "golden"
ADR_REPORT = ROOT / "docs" / "adr" / "002-evaluation-results.md"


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
        return _FakeResult()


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


def _normalize_csv(payload: dict[str, Any]) -> dict[str, Any]:
    rows = payload.get("raw", {}).get("table", {}).get("rows")
    if isinstance(rows, list):
        payload["raw"]["table"]["rows"] = [list(r) if isinstance(r, tuple) else r for r in rows]
    return payload


def _normalize_xlsx(payload: dict[str, Any]) -> dict[str, Any]:
    props = payload.get("raw", {}).get("workbook_properties")
    if isinstance(props, dict):
        props["created"] = None
        props["modified"] = None
    return payload


def _measure_extraction(fn):  # type: ignore[no-untyped-def]
    tracemalloc.start()
    t0 = perf_counter()
    payload = fn()
    elapsed_ms = (perf_counter() - t0) * 1000
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return payload, elapsed_ms, peak_bytes / 1024


def _extract_cases() -> dict[str, tuple[dict[str, Any], float, float]]:
    cases: dict[str, tuple[dict[str, Any], float, float]] = {}

    csv_payload = b"\n".join(
        [
            b"id,name,total",
            b"1,Ana,100",
            b"2,Luis,200",
            b"",
        ]
    )
    csv_actual, csv_elapsed, csv_peak_kib = _measure_extraction(
        lambda: CsvExtractor().extract_bytes(csv_payload, filename="sample.csv")
    )
    cases["csv_synthetic_golden.json"] = (_normalize_csv(csv_actual), csv_elapsed, csv_peak_kib)

    docx_actual, docx_elapsed, docx_peak_kib = _measure_extraction(
        lambda: DocxExtractor().extract_bytes(_build_docx_bytes(), filename="sample.docx")
    )
    cases["docx_synthetic_golden.json"] = (docx_actual, docx_elapsed, docx_peak_kib)

    pdf_actual, pdf_elapsed, pdf_peak_kib = _measure_extraction(
        lambda: PdfExtractor().extract_bytes(
            content=b"%PDF-1.4\\n%mock\\n",
            filename="sample.pdf",
            converter=_FakeConverter(),
            ocr_engine="rapidocr",
        )
    )
    cases["pdf_fake_golden.json"] = (pdf_actual, pdf_elapsed, pdf_peak_kib)

    xls_payload = _build_xls_bytes()
    xls_actual, xls_elapsed, xls_peak_kib = _measure_extraction(
        lambda: XlsExtractor().extract_bytes(xls_payload, filename="sample.xls")
    )
    source = xls_actual.get("summary", {}).get("source")
    if source == "calamine":
        cases["xls_synthetic_calamine_golden.json"] = (xls_actual, xls_elapsed, xls_peak_kib)
    elif source == "xlrd":
        cases["xls_synthetic_xlrd_golden.json"] = (xls_actual, xls_elapsed, xls_peak_kib)

    xls_extractor = XlsExtractor()

    def _fail_native(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("force xlrd")

    xls_extractor._extract_native = _fail_native  # type: ignore[assignment]
    xls_extractor._extract_normalized_with_libreoffice = lambda _p: None  # type: ignore[assignment]
    xls_xlrd, xls_xlrd_elapsed, xls_xlrd_peak_kib = _measure_extraction(
        lambda: xls_extractor.extract_bytes(xls_payload, filename="sample.xls")
    )
    cases["xls_synthetic_xlrd_golden.json"] = (xls_xlrd, xls_xlrd_elapsed, xls_xlrd_peak_kib)

    family_bytes = _build_xlsx_family_bytes()
    xlsx_actual, xlsx_elapsed, xlsx_peak_kib = _measure_extraction(
        lambda: XlsxExtractor().extract_bytes(family_bytes, filename="sample.xlsx")
    )
    cases["xlsx_synthetic_golden.json"] = (_normalize_xlsx(xlsx_actual), xlsx_elapsed, xlsx_peak_kib)

    xlsm_actual, xlsm_elapsed, xlsm_peak_kib = _measure_extraction(
        lambda: XlsxExtractor().extract_bytes(family_bytes, filename="sample.xlsm")
    )
    cases["xlsm_synthetic_golden.json"] = (_normalize_xlsx(xlsm_actual), xlsm_elapsed, xlsm_peak_kib)

    return cases


def _load_golden(name: str) -> dict[str, Any]:
    return json.loads((GOLDEN_DIR / name).read_text(encoding="utf-8"))


def _count_leaves(value: Any) -> int:
    if isinstance(value, dict):
        return sum(_count_leaves(v) for v in value.values())
    if isinstance(value, list):
        return sum(_count_leaves(v) for v in value)
    return 1


def _diff(expected: Any, actual: Any, path: str = "$") -> list[str]:
    diffs: list[str] = []
    if type(expected) is not type(actual):
        return [f"{path}: type {type(expected).__name__} != {type(actual).__name__}"]

    if isinstance(expected, dict):
        exp_keys = set(expected.keys())
        act_keys = set(actual.keys())
        for missing in sorted(exp_keys - act_keys):
            diffs.append(f"{path}.{missing}: missing_in_actual")
        for extra in sorted(act_keys - exp_keys):
            diffs.append(f"{path}.{extra}: unexpected_in_actual")
        for key in sorted(exp_keys & act_keys):
            diffs.extend(_diff(expected[key], actual[key], f"{path}.{key}"))
        return diffs

    if isinstance(expected, list):
        if len(expected) != len(actual):
            diffs.append(f"{path}: len {len(expected)} != {len(actual)}")
            return diffs
        for idx, (exp_item, act_item) in enumerate(zip(expected, actual)):
            diffs.extend(_diff(exp_item, act_item, f"{path}[{idx}]"))
        return diffs

    if expected != actual:
        diffs.append(f"{path}: {expected!r} != {actual!r}")
    return diffs


def _warnings_count(payload: dict[str, Any]) -> int:
    summary = payload.get("summary", {})
    if isinstance(summary, dict):
        warnings = summary.get("warnings")
        if isinstance(warnings, list):
            return len(warnings)
    return 0


def _render_report(rows: list[dict[str, Any]]) -> str:
    lines = [
        "# ADR-002 Evaluation Results",
        "",
        "Fecha: 2026-03-12",
        "",
        "## Golden Diff Summary",
        "",
        "| Case | Fields Present | Fields Correct | Diff Count | Warnings | Elapsed ms | Peak KiB | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]

    total_diff = 0
    for row in rows:
        total_diff += row["diff_count"]
        lines.append(
            f"| {row['case']} | {row['fields_present']} | {row['fields_correct']} | "
            f"{row['diff_count']} | {row['warnings']} | {row['elapsed_ms']:.2f} | "
            f"{row['peak_kib']:.2f} | {row['status']} |"
        )

    lines.extend(
        [
            "",
            "## Result",
            "",
            f"- Cases evaluados: {len(rows)}",
            f"- Diff total: {total_diff}",
            "- Criterio: diff_count = 0 por caso",
        ]
    )

    with_diffs = [r for r in rows if r["diff_count"] > 0]
    if with_diffs:
        lines.extend(["", "## Diff Details", ""])
        for row in with_diffs:
            lines.append(f"### {row['case']}")
            for item in row["diffs"][:50]:
                lines.append(f"- {item}")
            if len(row["diffs"]) > 50:
                lines.append(f"- ... {len(row['diffs']) - 50} diffs adicionales")
            lines.append("")

    return "\n".join(lines) + "\n"


def run() -> int:
    cases = _extract_cases()
    rows: list[dict[str, Any]] = []

    for golden_name, (actual, elapsed_ms, peak_kib) in cases.items():
        expected = _load_golden(golden_name)
        diffs = _diff(expected, actual)
        fields_present = _count_leaves(actual)
        fields_correct = max(fields_present - len(diffs), 0)
        rows.append(
            {
                "case": golden_name,
                "fields_present": fields_present,
                "fields_correct": fields_correct,
                "diff_count": len(diffs),
                "warnings": _warnings_count(actual),
                "elapsed_ms": elapsed_ms,
                "peak_kib": peak_kib,
                "status": "ok" if not diffs else "diff",
                "diffs": diffs,
            }
        )

    ADR_REPORT.write_text(_render_report(rows), encoding="utf-8")

    failed = [r for r in rows if r["diff_count"] > 0]
    print(json.dumps({"report": str(ADR_REPORT), "cases": len(rows), "failed": len(failed)}, ensure_ascii=True))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run())
