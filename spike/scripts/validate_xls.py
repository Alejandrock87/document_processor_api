from pathlib import Path
import shutil
import subprocess

from python_calamine import CalamineWorkbook
from openpyxl import load_workbook
import xlrd

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"


def run() -> None:
    candidates = list((CORPUS_DIR / "synthetic").glob("*.xls"))
    if not candidates:
        print("No .xls file found under spike/corpus/synthetic")
        return

    target = candidates[0]
    print({"target": str(target)})

    wb = CalamineWorkbook.from_path(str(target))
    calamine_has_formula_text = False
    for sheet in wb.sheet_names:
        ws = wb.get_sheet_by_name(sheet)
        rows = ws.to_python()
        for row in rows:
            for cell in row:
                if isinstance(cell, str) and cell.startswith("="):
                    calamine_has_formula_text = True
        print({"sheet": sheet, "rows": len(rows), "merged_ranges": ws.merged_cell_ranges})

    print({"calamine_formula_text_detected": calamine_has_formula_text})

    legacy = xlrd.open_workbook(str(target), formatting_info=False)
    print({"xlrd_sheets": legacy.sheet_names()})

    # Try XLS -> XLSX normalization with LibreOffice if available.
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        print({"libreoffice_normalization": "skipped", "reason": "soffice_not_found"})
        return

    output_dir = CORPUS_DIR / "synthetic"
    proc = subprocess.run(
        [
            soffice,
            "--headless",
            "--convert-to",
            "xlsx",
            "--outdir",
            str(output_dir),
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    converted = output_dir / (target.stem + ".xlsx")
    if proc.returncode != 0 or not converted.exists():
        print(
            {
                "libreoffice_normalization": "failed",
                "returncode": proc.returncode,
                "stderr": proc.stderr[-300:],
            }
        )
        return

    wb_norm = load_workbook(converted, data_only=False)
    print(
        {
            "libreoffice_normalization": "ok",
            "converted_file": converted.name,
            "normalized_sheets": wb_norm.sheetnames,
        }
    )


if __name__ == "__main__":
    run()
