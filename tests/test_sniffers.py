from __future__ import annotations

from zipfile import ZipFile

from pypdf import PdfWriter

from core.sniffers.binary_sniffer import detect_type, is_libmagic_available, sniff_bytes
from core.sniffers.encryption_preflight import office_preflight_placeholder, pdf_is_encrypted
from core.sniffers.ole_inspector import is_ole_signature
from core.sniffers.ooxml_inspector import inspect_ooxml


def test_sniff_bytes_returns_size_and_sha256() -> None:
    payload = b"abc123"
    info = sniff_bytes(payload)
    assert info["size_bytes"] == 6
    assert len(info["sha256"]) == 64


def test_detect_type_pdf_with_misleading_extension() -> None:
    content = b"%PDF-1.4\n%mock\n"
    info = detect_type("fake.csv", content)
    assert info["detected_type"] == "pdf"
    assert info["detected_family"] == "pdf"


def test_detect_type_csv_fallback_when_extension_unknown() -> None:
    content = b"a,b\n1,2\n"
    info = detect_type("no_extension", content)
    assert info["detected_type"] in {"csv", "unknown"}


def test_is_ole_signature() -> None:
    assert is_ole_signature(bytes.fromhex("D0CF11E0A1B11AE1") + b"x") is True
    assert is_ole_signature(b"not-ole") is False


def test_inspect_ooxml_word_and_excel(tmp_path) -> None:
    docx_path = tmp_path / "sample.docx"
    with ZipFile(docx_path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")

    xlsx_path = tmp_path / "sample.xlsm"
    with ZipFile(xlsx_path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", b"dummy")

    docx_info = inspect_ooxml(str(docx_path))
    xlsx_info = inspect_ooxml(str(xlsx_path))

    assert docx_info["is_ooxml"] is True
    assert docx_info["has_word"] is True
    assert docx_info["has_xl"] is False

    assert xlsx_info["is_ooxml"] is True
    assert xlsx_info["has_word"] is False
    assert xlsx_info["has_xl"] is True
    assert xlsx_info["has_vba"] is True


def test_pdf_is_encrypted(tmp_path) -> None:
    encrypted_path = tmp_path / "enc.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    with encrypted_path.open("wb") as fh:
        writer.write(fh)

    assert pdf_is_encrypted(str(encrypted_path)) is True


def test_office_preflight_placeholder_shape(tmp_path) -> None:
    target = tmp_path / "dummy.xlsx"
    target.write_bytes(b"x")

    out = office_preflight_placeholder(str(target))
    assert out["path"].endswith("dummy.xlsx")
    assert out["encrypted"] is False


def test_libmagic_available_returns_bool() -> None:
    assert isinstance(is_libmagic_available(), bool)
