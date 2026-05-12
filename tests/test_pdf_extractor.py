from core.extractors.pdf_extractor import PdfExtractor
import pytest


class _FakeDoc:
    def __init__(self) -> None:
        self.pages = [object(), object()]
        self.tables = [self._Table()]

    class _Table:
        def export_to_markdown(self) -> str:
            return "| a | b |"

    def export_to_markdown(self) -> str:
        return "Page 1 text\nPage 2 text"


class _FakeResult:
    def __init__(self) -> None:
        self.document = _FakeDoc()


class _FakeConverter:
    def convert(self, path: str) -> _FakeResult:
        assert path.endswith(".pdf")
        return _FakeResult()


def test_pdf_extractor_parses_with_injected_converter() -> None:
    extractor = PdfExtractor()
    result = extractor.extract_bytes(
        content=b"%PDF-1.4\n%mock\n",
        filename="sample.pdf",
        converter=_FakeConverter(),
    )

    assert result["summary"]["pages"] == 2
    assert result["summary"]["detected_tables"] == 1
    assert result["summary"]["text_chars"] > 0
    assert result["summary"]["ocr"]["used"] is True
    assert result["summary"]["ocr"]["engine"] == "rapidocr"
    assert result["summary"]["ocr"]["model_version"] is None
    assert len(result["raw"]["pages"]) == 2
    assert result["raw"]["tables"][0]["text_preview"] == "| a | b |"


def test_pdf_extractor_allows_custom_ocr_engine_label() -> None:
    extractor = PdfExtractor()
    result = extractor.extract_bytes(
        content=b"%PDF-1.4\n%mock\n",
        filename="sample.pdf",
        converter=_FakeConverter(),
        ocr_engine="custom_backend",
    )
    assert result["summary"]["ocr"]["engine"] == "custom_backend"


class _FakeMistralClient:
    def process_pdf_file(self, path: str) -> dict:
        assert path.endswith(".pdf")
        return {
            "model": "mistral-document-ai-2512",
            "usage_info": {"pages_processed": 2},
            "pages": [
                {
                    "index": 0,
                    "markdown": "# Hoja 1\nTexto OCR",
                    "images": [],
                    "tables": [
                        {
                            "id": "table_1",
                            "content": "| a | b |\n|---|---|\n| 1 | 2 |",
                            "format": "markdown",
                        }
                    ],
                    "dimensions": {"dpi": 200, "width": 1000, "height": 1500},
                },
                {
                    "index": 1,
                    "markdown": "# Hoja 2\nMas texto",
                    "images": [
                        {
                            "id": "img_1",
                            "top_left_x": 10,
                            "top_left_y": 20,
                            "bottom_right_x": 30,
                            "bottom_right_y": 40,
                            "image_annotation": '{"label":"stamp"}',
                        }
                    ],
                    "tables": [],
                    "dimensions": {"dpi": 200, "width": 1000, "height": 1500},
                    "header": "Encabezado",
                    "footer": "Pie",
                    "hyperlinks": ["https://example.test"],
                },
            ],
        }


def test_pdf_extractor_supports_mistral_client() -> None:
    extractor = PdfExtractor()
    result = extractor.extract_bytes(
        content=b"%PDF-1.4\n%mock\n",
        filename="sample.pdf",
        mistral_client=_FakeMistralClient(),
        ocr_engine="mistral_azure",
    )

    assert result["summary"]["pages"] == 2
    assert result["summary"]["detected_tables"] == 1
    assert result["summary"]["detected_images"] == 1
    assert result["summary"]["ocr"]["engine"] == "mistral_azure"
    assert result["summary"]["ocr"]["model_version"] == "mistral-document-ai-2512"
    assert result["summary"]["ocr"]["pages_processed"] == 2
    assert result["normalized"]["tables"][0]["markdown"].startswith("| a | b |")
    assert result["raw"]["pages"][1]["header"] == "Encabezado"


def test_pdf_extractor_requires_mistral_client_when_backend_selected() -> None:
    extractor = PdfExtractor()

    with pytest.raises(RuntimeError, match="missing_mistral_azure_client"):
        extractor.extract_bytes(
            content=b"%PDF-1.4\n%mock\n",
            filename="sample.pdf",
            ocr_engine="mistral_azure",
        )
