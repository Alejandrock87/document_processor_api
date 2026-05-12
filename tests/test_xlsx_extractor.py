from io import BytesIO
import os
import tempfile

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as XlImage
from openpyxl.worksheet.table import Table, TableStyleInfo
from PIL import Image as PilImage

from core.extractors.xlsx_extractor import XlsxExtractor


def _build_workbook_bytes() -> bytes:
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

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def test_xlsx_extractor_returns_tier1_fields() -> None:
    extractor = XlsxExtractor()
    result = extractor.extract_bytes(_build_workbook_bytes(), filename="sample.xlsx")

    assert result["summary"]["sheets"] == 1
    assert result["summary"]["has_formulas"] is True
    assert result["summary"]["named_tables"] == 1
    assert result["summary"]["detected_comments"] == 1
    assert result["summary"]["detected_hyperlinks"] == 1
    assert result["summary"]["detected_charts"] == 0
    assert result["summary"]["detected_images"] == 0
    assert result["summary"]["detected_pivots"] == 0

    sheet = result["raw"]["sheets"][0]
    assert sheet["name"] == "Ventas"
    assert "A4:B4" in sheet["merged_ranges"]
    assert sheet["named_tables"][0]["name"] == "SalesTable"

    formula_cells = [c for c in sheet["cells"] if c["address"] == "D2"]
    assert formula_cells
    assert formula_cells[0]["formula_text"] == "=B2*C2"
    assert formula_cells[0]["calculation_source"] == "file_cache"


def test_xlsx_extractor_returns_tier2_chart_and_image_metadata() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Tier2"

    ws["A1"] = "Categoria"
    ws["B1"] = "Valor"
    ws["A2"] = "A"
    ws["B2"] = 10
    ws["A3"] = "B"
    ws["B3"] = 20

    chart = BarChart()
    chart.title = "Totales"
    data = Reference(ws, min_col=2, min_row=1, max_row=3)
    chart.add_data(data, titles_from_data=True)
    ws.add_chart(chart, "E2")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp_img:
        image_path = tmp_img.name

    try:
        PilImage.new("RGB", (8, 8), color=(255, 0, 0)).save(image_path)
        ws.add_image(XlImage(image_path), "G2")

        out = BytesIO()
        wb.save(out)

        result = XlsxExtractor().extract_bytes(out.getvalue(), filename="tier2.xlsx")
        sheet = result["raw"]["sheets"][0]

        assert result["summary"]["detected_charts"] == 1
        assert result["summary"]["detected_images"] == 1
        assert result["summary"]["detected_pivots"] == 0

        assert len(sheet["charts"]) == 1
        assert sheet["charts"][0]["chart_type"] == "BarChart"

        assert len(sheet["images"]) == 1
        assert sheet["images"][0]["width"] > 0
        assert sheet["images"][0]["height"] > 0
        assert sheet["pivots"] == []
    finally:
        try:
            os.unlink(image_path)
        except FileNotFoundError:
            pass
