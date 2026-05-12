import base64
import binascii
from io import BytesIO
import json
from typing import Any, cast
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
import msoffcrypto
from pypdf import PdfReader

from api.config import Settings, get_settings
from api.pdf_backends import (
    SUPPORTED_PDF_BACKENDS,
    resolve_pdf_backend_dependencies,
)
from core.extractors.csv_extractor import CsvExtractor
from core.extractors.docx_extractor import DocxExtractor
from core.extractors.pdf_extractor import PdfExtractor
from core.extractors.xls_extractor import XlsExtractor
from core.extractors.xlsx_extractor import XlsxExtractor
from core.extractors.router import resolve_extractor
from core.models.output_schemas import ExtractionResponse
from core.sniffers.binary_sniffer import detect_type, sniff_bytes

router = APIRouter(tags=["extract"])
csv_extractor = CsvExtractor()
docx_extractor = DocxExtractor()
pdf_extractor = PdfExtractor()
xls_extractor = XlsExtractor()
xlsx_extractor = XlsxExtractor()


def _read_pdf_backend_override(request: Request) -> str | None:
    raw_value = request.headers.get("x-pdf-backend")
    if raw_value is None:
        return None
    value = raw_value.strip().lower()
    if not value:
        return None
    if value not in SUPPORTED_PDF_BACKENDS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported x-pdf-backend. Allowed: {', '.join(sorted(SUPPORTED_PDF_BACKENDS))}",
        )
    return value


def _preflight_encryption(detected_type: str, content: bytes, password: str | None) -> dict[str, Any]:
    encrypted = False
    unlocked = False
    status_override: str | None = None
    warnings: list[str] = []

    if detected_type == "pdf":
        try:
            reader = PdfReader(BytesIO(content))
            encrypted = bool(reader.is_encrypted)
            if encrypted:
                if not password:
                    status_override = "needs_password"
                else:
                    ok = bool(reader.decrypt(password))
                    if ok:
                        unlocked = True
                    else:
                        status_override = "invalid_password"
        except Exception:
            warnings.append("pdf_preflight_failed")

    if detected_type in {"docx", "xlsx", "xlsm", "xls"}:
        try:
            office = msoffcrypto.OfficeFile(BytesIO(content))
            encrypted = bool(office.is_encrypted())
            if encrypted:
                if not password:
                    status_override = "needs_password"
                else:
                    try:
                        office.load_key(password=password)
                        office.decrypt(BytesIO())
                        unlocked = True
                    except Exception:
                        status_override = "invalid_password"
        except Exception:
            # Non-encrypted OOXML and non-Office files can fail this check safely.
            pass

    return {
        "encrypted": encrypted,
        "unlocked": unlocked,
        "status_override": status_override,
        "warnings": warnings,
    }


def _build_result(
    index: int,
    filename: str,
    content: bytes,
    password: str | None = None,
    client_file_id: str | None = None,
    max_file_size_bytes: int | None = None,
    docling_converter: Any | None = None,
    mistral_azure_client: Any | None = None,
    default_ocr_backend: str | None = None,
    pdf_backend_override: str | None = None,
) -> dict[str, Any]:
    resolved_client_file_id = client_file_id or f"f{index}"

    if not content:
        return {
            "client_file_id": resolved_client_file_id,
            "file_id": f"file_{index:03d}",
            "status": "corrupted",
            "error": "empty_file",
            "input": {
                "filename": filename,
                "size_bytes": 0,
                "password_provided": bool(password),
            },
        }

    if max_file_size_bytes is not None and len(content) > max_file_size_bytes:
        return {
            "client_file_id": resolved_client_file_id,
            "file_id": f"file_{index:03d}",
            "status": "too_large",
            "error": "file_too_large",
            "input": {
                "filename": filename,
                "size_bytes": len(content),
                "max_file_size_bytes": max_file_size_bytes,
                "password_provided": bool(password),
            },
        }

    hash_data = sniff_bytes(content)
    type_data = detect_type(filename, content)
    route = resolve_extractor(type_data["detected_type"])
    preflight = _preflight_encryption(type_data["detected_type"], content, password)
    resolved_pdf_backend_override = pdf_backend_override if type_data["detected_type"] == "pdf" else None

    ext_type_map = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".xlsx": "xlsx",
        ".xlsm": "xlsm",
        ".xls": "xls",
        ".csv": "csv",
    }
    extension_expected_type = ext_type_map.get(type_data.get("extension", ""))

    status = "ok" if route != "unsupported" else "unsupported_type"
    if preflight["status_override"] is not None:
        status = str(preflight["status_override"])

    warnings = []
    if route == "unsupported":
        warnings.append("unsupported_file_type")
    if extension_expected_type and extension_expected_type != type_data["detected_type"]:
        warnings.append("extension_mismatch")
    warnings.extend(preflight["warnings"])

    extracted_content: dict[str, Any] = {
        "summary": {
            "bytes_received": hash_data["size_bytes"],
        }
    }

    if status == "ok" and type_data["detected_type"] == "csv":
        try:
            extracted_content = csv_extractor.extract_bytes(content=content, filename=filename)
        except Exception:
            warnings.append("csv_extraction_failed")

    if status == "ok" and type_data["detected_type"] in {"xlsx", "xlsm"}:
        try:
            extracted_content = xlsx_extractor.extract_bytes(content=content, filename=filename)
        except Exception:
            warnings.append("xlsx_extraction_failed")

    if status == "ok" and type_data["detected_type"] == "xls":
        try:
            extracted_content = xls_extractor.extract_bytes(content=content, filename=filename)
        except Exception:
            warnings.append("xls_extraction_failed")

    if status == "ok" and type_data["detected_type"] == "docx":
        try:
            extracted_content = docx_extractor.extract_bytes(content=content, filename=filename)
        except Exception:
            warnings.append("docx_extraction_failed")

    if status == "ok" and type_data["detected_type"] == "pdf":
        try:
            extracted_content = pdf_extractor.extract_bytes(
                content=content,
                filename=filename,
                converter=docling_converter,
                mistral_client=mistral_azure_client,
                ocr_engine=resolved_pdf_backend_override or default_ocr_backend,
            )
        except Exception:
            warnings.append("pdf_extraction_failed")

    return {
        "client_file_id": resolved_client_file_id,
        "file_id": f"file_{index:03d}",
        "status": status,
        "input": {
            "filename": filename,
            "size_bytes": hash_data["size_bytes"],
            "sha256": hash_data["sha256"],
            "detected_type": type_data["detected_type"],
            "detected_family": type_data["detected_family"],
            "detected_mime": type_data["detected_mime"],
            "mime_source": type_data["mime_source"],
            "extension": type_data["extension"],
            "password_provided": bool(password),
            "encrypted": bool(preflight["encrypted"]),
            "unlocked": bool(preflight["unlocked"]),
        },
        "extraction": {
            "route": route,
            "extractor": route,
            "warnings": warnings,
        },
        "content": {
            **extracted_content,
        },
    }


@router.post("/extract")
async def extract(request: Request) -> ExtractionResponse:
    settings = cast(Settings, getattr(request.app.state, "settings", get_settings()))
    request_pdf_backend = _read_pdf_backend_override(request)
    request_id = str(uuid4())
    results: list[dict] = []

    def build_result_with_pdf_backend(
        index: int,
        filename: str,
        content: bytes,
        password: str | None = None,
        client_file_id: str | None = None,
    ) -> dict[str, Any]:
        docling_converter = None
        mistral_azure_client = None
        resolved_override = None
        detected_type = None

        if content:
            try:
                detected_type = detect_type(filename, content)["detected_type"]
            except Exception:
                detected_type = None

        if detected_type == "pdf":
            _, docling_converter, mistral_azure_client = resolve_pdf_backend_dependencies(
                request.app,
                settings,
                request_pdf_backend,
            )
            resolved_override = request_pdf_backend

        return _build_result(
            index,
            filename,
            content,
            password=password,
            client_file_id=client_file_id,
            max_file_size_bytes=settings.max_file_size_bytes,
            docling_converter=docling_converter,
            mistral_azure_client=mistral_azure_client,
            default_ocr_backend=settings.default_ocr_backend,
            pdf_backend_override=resolved_override,
        )

    content_type = (request.headers.get("content-type") or "").lower()

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        uploads = form.getlist("files")
        if not uploads:
            raise HTTPException(status_code=400, detail="No files were provided")
        if len(uploads) > settings.max_files_per_request:
            raise HTTPException(
                status_code=400,
                detail=f"Too many files. Max allowed: {settings.max_files_per_request}",
            )

        manifest_by_index: dict[int, dict[str, Any]] = {}
        manifest_by_filename: dict[str, dict[str, Any]] = {}
        manifest_raw = form.get("manifest")
        if manifest_raw:
            try:
                manifest = json.loads(str(manifest_raw))
                for idx, item in enumerate(manifest.get("files", []), start=1):
                    if isinstance(item, dict):
                        manifest_by_index[idx] = item
                        filename_key = item.get("filename")
                        if isinstance(filename_key, str) and filename_key:
                            manifest_by_filename[filename_key] = item
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="Invalid JSON in manifest field")

        for index, item in enumerate(uploads, start=1):
            if not hasattr(item, "read"):
                continue
            content = await item.read()  # type: ignore[attr-defined]
            filename = getattr(item, "filename", None) or f"file_{index}"
            manifest_item = manifest_by_filename.get(filename) or manifest_by_index.get(index) or {}
            password = manifest_item.get("password")
            client_file_id = manifest_item.get("client_file_id")
            results.append(build_result_with_pdf_backend(index, filename, content, password, client_file_id))

    elif content_type.startswith("application/octet-stream"):
        content = await request.body()
        filename = request.headers.get("x-filename", "upload.bin")
        password = request.headers.get("x-file-password")
        client_file_id = request.headers.get("x-client-file-id")
        results.append(build_result_with_pdf_backend(1, filename, content, password, client_file_id))

    elif content_type.startswith("application/json"):
        payload = await request.json()
        files = payload.get("files", [])
        if not isinstance(files, list) or not files:
            raise HTTPException(status_code=400, detail="JSON payload must include non-empty files[]")

        for index, item in enumerate(files, start=1):
            filename = item.get("filename") or f"file_{index}"
            encoded = item.get("content_base64") or item.get("contentBase64")
            password = item.get("password")
            client_file_id = item.get("client_file_id")
            if not encoded:
                results.append(
                    build_result_with_pdf_backend(index, filename, b"", password, client_file_id)
                )
                continue

            try:
                content = base64.b64decode(encoded)
            except (binascii.Error, ValueError):
                raise HTTPException(status_code=400, detail=f"Invalid base64 in files[{index - 1}]")

            results.append(build_result_with_pdf_backend(index, filename, content, password, client_file_id))

    else:
        raise HTTPException(status_code=415, detail="Unsupported Content-Type")

    return ExtractionResponse(
        request_id=request_id,
        schema_version="3.0.0",
        results=results,
    )
