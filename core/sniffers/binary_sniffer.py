import hashlib
import mimetypes
from pathlib import Path

try:
    import magic  # type: ignore
except Exception:  # pragma: no cover - platform-specific availability
    magic = None


def is_libmagic_available() -> bool:
    if magic is None:
        return False
    try:
        _ = magic.from_buffer(b"%PDF-1.7", mime=True)
        return True
    except Exception:
        return False


def sniff_bytes(content: bytes) -> dict:
    return {
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def detect_type(filename: str, content: bytes) -> dict:
    ext = Path(filename).suffix.lower()
    mime_source = "fallback"

    if is_libmagic_available():
        try:
            mime = magic.from_buffer(content[:2048], mime=True)
            mime_source = "libmagic"
        except Exception:
            mime = None
    else:
        mime = None

    if not mime:
        guessed, _ = mimetypes.guess_type(filename)
        mime = guessed

    # Trust PDF magic bytes over extension/mimetype guesses.
    if content.startswith(b"%PDF"):
        mime = "application/pdf"

    if not mime:
        mime = "application/octet-stream"

    ext_map = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".xlsx": "xlsx",
        ".xlsm": "xlsm",
        ".xls": "xls",
        ".csv": "csv",
    }

    detected_type = ext_map.get(ext, "unknown")

    # MIME override for common CSV and PDF cases when extension is misleading.
    if mime == "application/pdf":
        detected_type = "pdf"
    elif mime in {"text/plain", "text/csv", "application/csv"} and detected_type == "unknown":
        detected_type = "csv"

    family_map = {
        "pdf": "pdf",
        "docx": "document",
        "xlsx": "spreadsheet",
        "xlsm": "spreadsheet",
        "xls": "spreadsheet",
        "csv": "spreadsheet",
    }

    return {
        "detected_type": detected_type,
        "detected_family": family_map.get(detected_type, "unknown"),
        "detected_mime": mime,
        "mime_source": mime_source,
        "extension": ext,
    }
