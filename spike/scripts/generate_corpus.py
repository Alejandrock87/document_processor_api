from __future__ import annotations

from io import BytesIO
from pathlib import Path

from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
import xlwt

BASE = Path(__file__).resolve().parents[1] / "corpus"
SYNTH = BASE / "synthetic"
PROTECTED = BASE / "protected"
PASSWORD = "Passw0rd!2026"


def _ensure_dirs() -> None:
    SYNTH.mkdir(parents=True, exist_ok=True)
    PROTECTED.mkdir(parents=True, exist_ok=True)


def create_digital_pdf() -> Path:
    out = SYNTH / "synthetic_digital_table.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter)
    data = [
        ["ID", "Concepto", "Cantidad", "Total"],
        ["1", "Servicio A", "2", "120.00"],
        ["2", "Servicio B", "1", "80.00"],
        ["3", "Soporte", "3", "210.00"],
    ]
    table = Table(data)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 1, colors.black),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    doc.build([table])
    return out


def create_xls() -> Path:
    out = SYNTH / "synthetic_legacy.xls"
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Ventas")

    ws.write(0, 0, "Producto")
    ws.write(0, 1, "Precio")
    ws.write(0, 2, "Cantidad")
    ws.write(0, 3, "Total")

    ws.write(1, 0, "A")
    ws.write(1, 1, 100)
    ws.write(1, 2, 2)
    ws.write(1, 3, xlwt.Formula("B2*C2"))

    ws.write(2, 0, "B")
    ws.write(2, 1, 80)
    ws.write(2, 2, 1)
    ws.write(2, 3, xlwt.Formula("B3*C3"))

    ws.write_merge(4, 4, 0, 2, "Resumen")

    ws2 = wb.add_sheet("Inventario")
    ws2.write(0, 0, "Item")
    ws2.write(0, 1, "Stock")
    ws2.write(1, 0, "Cable")
    ws2.write(1, 1, 45)

    wb.save(str(out))
    return out


def create_xlsm() -> Path:
    out = SYNTH / "synthetic_macro.xlsm"
    wb = Workbook()
    ws = wb.active
    ws.title = "Datos"
    ws["A1"] = "Valor 1"
    ws["B1"] = "Valor 2"
    ws["C1"] = "Suma"
    ws["A2"] = 10
    ws["B2"] = 20
    ws["C2"] = "=A2+B2"
    wb.save(str(out))
    return out


def create_csvs() -> list[Path]:
    utf8 = SYNTH / "synthetic_utf8.csv"
    semicolon = SYNTH / "synthetic_semicolon.csv"
    no_header = SYNTH / "synthetic_no_header.csv"

    utf8.write_text("id,nombre,monto\n1,Ana,100.5\n2,Luis,200.0\n", encoding="utf-8")
    semicolon.write_text("id;ciudad;pais\n1;Bogota;CO\n2;Lima;PE\n", encoding="utf-8")
    no_header.write_text("3,ItemA,12\n4,ItemB,19\n", encoding="latin-1")
    return [utf8, semicolon, no_header]


def create_protected_pdf(source_pdf: Path) -> Path:
    out = PROTECTED / "protected_sample.pdf"
    reader = PdfReader(str(source_pdf))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(PASSWORD)
    with out.open("wb") as fh:
        writer.write(fh)
    return out


def create_protected_xlsx() -> Path:
    source = SYNTH / "synthetic_protected_source.xlsx"
    out = PROTECTED / "protected_sample.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "Secret"
    ws["A1"] = "dato"
    ws["B1"] = "valor"
    ws["A2"] = "monto"
    ws["B2"] = 999
    wb.save(str(source))

    with source.open("rb") as in_fh, out.open("wb") as out_fh:
        office = OOXMLFile(in_fh)
        office.encrypt(PASSWORD, out_fh)

    return out


def main() -> None:
    _ensure_dirs()

    pdf = create_digital_pdf()
    xls = create_xls()
    xlsm = create_xlsm()
    csvs = create_csvs()
    protected_pdf = create_protected_pdf(pdf)
    protected_xlsx = create_protected_xlsx()

    print("generated", pdf.name)
    print("generated", xls.name)
    print("generated", xlsm.name)
    for csv_path in csvs:
        print("generated", csv_path.name)
    print("generated", protected_pdf.name)
    print("generated", protected_xlsx.name)


if __name__ == "__main__":
    main()
