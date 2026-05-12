from io import BytesIO

import xlwt

from core.extractors.xls_extractor import XlsExtractor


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

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def test_xls_extractor_returns_sheet_data() -> None:
    extractor = XlsExtractor()
    result = extractor.extract_bytes(_build_xls_bytes(), filename="sample.xls")

    assert result["summary"]["sheets"] == 1
    assert result["summary"]["cells"] > 0
    assert result["summary"]["source"] in {"calamine", "xlrd"}
    assert result["raw"]["sheets"][0]["name"] == "Ventas"


def test_xls_extractor_prefers_normalized_route_after_native_failure(monkeypatch) -> None:
    extractor = XlsExtractor()

    def _fail_native(path, warnings, fallbacks_applied, transformations_applied):  # type: ignore[no-untyped-def]
        raise RuntimeError("native failed")

    def _normalized(path):  # type: ignore[no-untyped-def]
        return {
            "raw": {"sheets": [{"name": "Normalized"}]},
            "normalized": {"full_text": "Normalized"},
            "summary": {"sheets": 1},
        }

    monkeypatch.setattr(extractor, "_extract_native", _fail_native)
    monkeypatch.setattr(extractor, "_extract_normalized_with_libreoffice", _normalized)

    result = extractor.extract_bytes(_build_xls_bytes(), filename="sample.xls")
    assert result["summary"]["source"] == "libreoffice_openpyxl"
    assert "libreoffice_normalization" in result["summary"]["fallbacks_applied"]
    assert "xls_to_xlsx_libreoffice" in result["summary"]["transformations_applied"]
    assert "conversion_may_alter_format" in result["summary"]["loss_flags"]
