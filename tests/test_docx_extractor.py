from io import BytesIO

from docx import Document

from core.extractors.docx_extractor import DocxExtractor


def _build_docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Reporte", level=1)
    document.add_paragraph("Linea uno")
    document.add_paragraph("Linea dos")

    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "campo"
    table.cell(0, 1).text = "valor"
    table.cell(1, 0).text = "id"
    table.cell(1, 1).text = "123"

    out = BytesIO()
    document.save(out)
    return out.getvalue()


def test_docx_extractor_returns_sections_paragraphs_and_tables() -> None:
    extractor = DocxExtractor()
    result = extractor.extract_bytes(_build_docx_bytes(), filename="sample.docx")

    assert result["summary"]["sections"] >= 1
    assert result["summary"]["paragraphs"] >= 2
    assert result["summary"]["tables"] == 1
    assert "hyperlinks" in result["summary"]
    assert "images" in result["summary"]

    assert result["raw"]["sections"]
    assert result["raw"]["paragraphs"]
    assert result["raw"]["tables"][0]["rows"][0] == ["campo", "valor"]
    assert isinstance(result["raw"]["hyperlinks"], list)
    assert isinstance(result["raw"]["images"], list)
    assert "Linea uno" in result["normalized"]["full_text"]
