from pathlib import Path

from pypdf import PdfReader


def pdf_is_encrypted(path: str) -> bool:
    reader = PdfReader(path)
    return bool(reader.is_encrypted)


def office_preflight_placeholder(path: str) -> dict:
    return {"path": str(Path(path)), "encrypted": False}
