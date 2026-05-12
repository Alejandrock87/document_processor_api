from pathlib import Path
import time

from openpyxl import load_workbook

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"


def _scan_workbook_for_artifacts(wb_formula, wb_values) -> dict:
    formulas = 0
    cached_values = 0
    comments = 0
    hyperlinks = 0
    merged_ranges = 0
    named_tables = 0

    for ws_formula, ws_value in zip(wb_formula.worksheets, wb_values.worksheets):
        merged_ranges += len(ws_formula.merged_cells.ranges)
        named_tables += len(ws_formula.tables)

        for row_formula, row_value in zip(ws_formula.iter_rows(), ws_value.iter_rows()):
            for cell_formula, cell_value in zip(row_formula, row_value):
                if isinstance(cell_formula.value, str) and cell_formula.value.startswith("="):
                    formulas += 1
                    if cell_value.value is not None:
                        cached_values += 1
                if cell_formula.comment is not None:
                    comments += 1
                if cell_formula.hyperlink is not None:
                    hyperlinks += 1

    return {
        "formulas": formulas,
        "cached_values": cached_values,
        "comments": comments,
        "hyperlinks": hyperlinks,
        "merged_ranges": merged_ranges,
        "named_tables": named_tables,
    }


def run() -> None:
    target_xlsx = CORPUS_DIR / "real" / "PRUEBAS_Informe de Entrega.xlsx"
    target_xlsm = CORPUS_DIR / "synthetic" / "synthetic_macro.xlsm"

    if not target_xlsx.exists():
        raise FileNotFoundError(f"XLSX not found: {target_xlsx}")
    if not target_xlsm.exists():
        raise FileNotFoundError(f"XLSM not found: {target_xlsm}")

    # Single-pass baseline (formulas only) for cost comparison.
    started = time.perf_counter()
    wb_single = load_workbook(target_xlsx, data_only=False, keep_links=True, rich_text=True)
    single_ms = (time.perf_counter() - started) * 1000

    # Double-pass fidelity mode.
    started = time.perf_counter()
    wb_formula = load_workbook(target_xlsx, data_only=False, keep_links=True, rich_text=True)
    formula_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    wb_values = load_workbook(target_xlsx, data_only=True, keep_links=True, rich_text=True)
    values_ms = (time.perf_counter() - started) * 1000

    artifacts = _scan_workbook_for_artifacts(wb_formula, wb_values)

    # XLSM access check with VBA preservation semantics.
    started = time.perf_counter()
    wb_xlsm = load_workbook(target_xlsm, keep_vba=True, data_only=False)
    xlsm_ms = (time.perf_counter() - started) * 1000
    xlsm_has_vba_archive = getattr(wb_xlsm, "vba_archive", None) is not None

    print(
        {
            "xlsx_file": target_xlsx.name,
            "xlsx_sheets": len(wb_formula.worksheets),
            "single_pass_ms": round(single_ms, 2),
            "double_pass_formula_ms": round(formula_ms, 2),
            "double_pass_values_ms": round(values_ms, 2),
            "double_pass_total_ms": round(formula_ms + values_ms, 2),
            "double_pass_extra_vs_single_ms": round((formula_ms + values_ms) - single_ms, 2),
            "artifacts": artifacts,
        }
    )

    print(
        {
            "xlsm_file": target_xlsm.name,
            "xlsm_sheets": len(wb_xlsm.worksheets),
            "keep_vba": True,
            "vba_archive_detected": xlsm_has_vba_archive,
            "xlsm_open_ms": round(xlsm_ms, 2),
        }
    )


if __name__ == "__main__":
    run()
