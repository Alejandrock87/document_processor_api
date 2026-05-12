from pathlib import Path

from docx import Document
from docx2python import docx2python

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"


def run() -> None:
    target = CORPUS_DIR / "real" / "PRUEBAS_Especificacion_Funcional.docx"
    if not target.exists():
        raise FileNotFoundError(f"DOCX not found: {target}")

    parsed = docx2python(str(target))
    doc = Document(str(target))

    print({
        "paragraphs_python_docx": len(doc.paragraphs),
        "tables_python_docx": len(doc.tables),
        "docx2python_sections": len(parsed.body),
        "has_footnotes": bool(parsed.footnotes),
        "has_endnotes": bool(parsed.endnotes),
        "has_comments": bool(parsed.comments),
    })


if __name__ == "__main__":
    run()
