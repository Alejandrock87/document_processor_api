from fastapi.testclient import TestClient
import base64
import io
from unittest.mock import patch

from docx import Document
from openpyxl import Workbook

from api.main import app
from api.config import get_settings
from pypdf import PdfWriter
import xlwt


def _make_docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Acta", level=1)
    document.add_paragraph("Documento de prueba")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "clave"
    table.cell(0, 1).text = "valor"
    table.cell(1, 0).text = "id"
    table.cell(1, 1).text = "001"

    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def test_extract_single_csv_file() -> None:
    client = TestClient(app)

    files = {
        "files": ("sample.csv", b"id,name\n1,Ana\n", "text/csv"),
    }
    response = client.post("/extract", files=files)

    assert response.status_code == 200
    body = response.json()

    assert body["schema_version"] == "3.0.0"
    assert len(body["results"]) == 1

    result = body["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "csv"
    assert result["extraction"]["route"] == "csv_extractor"
    assert result["content"]["summary"]["rows"] == 1
    assert result["content"]["summary"]["columns"] == 2
    assert result["content"]["raw"]["table"]["columns"] == ["id", "name"]


def test_extract_rejects_empty_file() -> None:
    client = TestClient(app)

    files = {
        "files": ("empty.pdf", b"", "application/pdf"),
    }
    response = client.post("/extract", files=files)

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["status"] == "corrupted"
    assert body["results"][0]["error"] == "empty_file"


def test_extract_octet_stream_adapter() -> None:
    client = TestClient(app)

    response = client.post(
        "/extract",
        content=b"id,name\n1,Ana\n",
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "from_octet.csv",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["status"] == "ok"
    assert body["results"][0]["input"]["filename"] == "from_octet.csv"
    assert body["results"][0]["input"]["detected_type"] == "csv"


def test_extract_json_base64_adapter() -> None:
    client = TestClient(app)
    raw = b"id,name\n1,Ana\n"
    payload = {
        "files": [
            {
                "filename": "from_json.csv",
                "content_base64": base64.b64encode(raw).decode("ascii"),
            }
        ]
    }

    response = client.post("/extract", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["status"] == "ok"
    assert body["results"][0]["input"]["filename"] == "from_json.csv"
    assert body["results"][0]["input"]["detected_type"] == "csv"


def _make_encrypted_pdf_bytes(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_extract_pdf_needs_password_when_missing() -> None:
    client = TestClient(app)
    enc_pdf = _make_encrypted_pdf_bytes("secret123")

    response = client.post(
        "/extract",
        content=enc_pdf,
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "secured.pdf",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "needs_password"
    assert result["input"]["encrypted"] is True
    assert result["input"]["unlocked"] is False


def test_extract_pdf_invalid_password() -> None:
    client = TestClient(app)
    enc_pdf = _make_encrypted_pdf_bytes("secret123")

    response = client.post(
        "/extract",
        content=enc_pdf,
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "secured.pdf",
            "x-file-password": "wrong",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "invalid_password"
    assert result["input"]["encrypted"] is True
    assert result["input"]["unlocked"] is False


def test_extract_pdf_valid_password_via_json() -> None:
    client = TestClient(app)
    enc_pdf = _make_encrypted_pdf_bytes("secret123")
    payload = {
        "files": [
            {
                "client_file_id": "secure1",
                "filename": "secured.pdf",
                "content_base64": base64.b64encode(enc_pdf).decode("ascii"),
                "password": "secret123",
            }
        ]
    }

    response = client.post("/extract", json=payload)

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["client_file_id"] == "secure1"
    assert result["status"] == "ok"
    assert result["input"]["encrypted"] is True
    assert result["input"]["unlocked"] is True


def test_extract_marks_too_large_when_file_exceeds_limit() -> None:
    client = TestClient(app)
    settings = get_settings()

    # Build payload one byte above configured limit.
    raw = b"a" * (settings.max_file_size_bytes + 1)
    response = client.post(
        "/extract",
        content=raw,
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "large.bin",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "too_large"
    assert result["error"] == "file_too_large"


def test_extract_rejects_too_many_files() -> None:
    client = TestClient(app)
    settings = get_settings()

    files = []
    for idx in range(settings.max_files_per_request + 1):
        files.append(("files", (f"f{idx}.csv", b"id,name\n1,Ana\n", "text/csv")))

    response = client.post("/extract", files=files)
    assert response.status_code == 400
    assert "Too many files" in response.json()["detail"]


def test_extract_xlsx_octet_stream_adapter() -> None:
    client = TestClient(app)

    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "id"
    ws["B1"] = "amount"
    ws["A2"] = 1
    ws["B2"] = "=A2*10"

    stream = io.BytesIO()
    wb.save(stream)

    response = client.post(
        "/extract",
        content=stream.getvalue(),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "sample.xlsx",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "xlsx"
    assert result["extraction"]["route"] == "xlsx_extractor"
    assert result["content"]["summary"]["sheets"] == 1
    assert result["content"]["summary"]["has_formulas"] is True


def test_extract_xls_octet_stream_adapter() -> None:
    client = TestClient(app)

    wb = xlwt.Workbook()
    ws = wb.add_sheet("Legacy")
    ws.write(0, 0, "id")
    ws.write(0, 1, "amount")
    ws.write(1, 0, 1)
    ws.write(1, 1, 200)

    stream = io.BytesIO()
    wb.save(stream)

    response = client.post(
        "/extract",
        content=stream.getvalue(),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "legacy.xls",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "xls"
    assert result["extraction"]["route"] == "xls_extractor"
    assert result["content"]["summary"]["sheets"] >= 1


def test_extract_docx_octet_stream_adapter() -> None:
    client = TestClient(app)

    response = client.post(
        "/extract",
        content=_make_docx_bytes(),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "sample.docx",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "docx"
    assert result["extraction"]["route"] == "docx_extractor"
    assert result["content"]["summary"]["paragraphs"] >= 1
    assert result["content"]["summary"]["tables"] == 1


def test_extract_pdf_octet_stream_route() -> None:
    client = TestClient(app)

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    stream = io.BytesIO()
    writer.write(stream)

    response = client.post(
        "/extract",
        content=stream.getvalue(),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "sample.pdf",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "pdf"
    assert result["extraction"]["route"] == "pdf_extractor"


def test_extract_warns_on_misleading_extension() -> None:
    client = TestClient(app)

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    stream = io.BytesIO()
    writer.write(stream)

    response = client.post(
        "/extract",
        content=stream.getvalue(),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "looks_like_csv.csv",
        },
    )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ok"
    assert result["input"]["detected_type"] == "pdf"
    assert "extension_mismatch" in result["extraction"]["warnings"]


def test_extract_pdf_override_uses_requested_backend_header() -> None:
    client = TestClient(app)

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    stream = io.BytesIO()
    writer.write(stream)

    fake_result = {
        "raw": {"pages": [], "blocks": [], "tables": [], "images": []},
        "normalized": {"full_text": "", "tables": []},
        "summary": {
            "pages": 1,
            "detected_tables": 0,
            "detected_images": 0,
            "text_chars": 0,
            "ocr": {
                "used": True,
                "engine": "mistral_azure",
                "model_version": "mistral-document-ai-2512",
            },
        },
    }

    with patch("api.routes.extract.resolve_pdf_backend_dependencies") as resolve_deps:
        with patch("api.routes.extract.pdf_extractor.extract_bytes", return_value=fake_result) as extract_pdf:
            resolve_deps.return_value = ("mistral_azure", None, object())
            response = client.post(
                "/extract",
                content=stream.getvalue(),
                headers={
                    "content-type": "application/octet-stream",
                    "x-filename": "sample.pdf",
                    "x-pdf-backend": "mistral_azure",
                },
            )

    assert response.status_code == 200
    resolve_deps.assert_called_once()
    assert extract_pdf.call_args.kwargs["ocr_engine"] == "mistral_azure"


def test_extract_rejects_invalid_pdf_override_header() -> None:
    client = TestClient(app)
    response = client.post(
        "/extract",
        content=b"id,name\n1,Ana\n",
        headers={
            "content-type": "application/octet-stream",
            "x-filename": "sample.csv",
            "x-pdf-backend": "invalid_backend",
        },
    )

    assert response.status_code == 400
    assert "Unsupported x-pdf-backend" in response.json()["detail"]
