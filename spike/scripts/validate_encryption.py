from pathlib import Path
from io import BytesIO

import msoffcrypto
from pypdf import PdfReader

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"
PASSWORD = "Passw0rd!2026"
WRONG_PASSWORD = "bad-password"


def run() -> None:
    protected_dir = CORPUS_DIR / "protected"

    pdfs = list(protected_dir.glob("*.pdf"))
    offices = list(protected_dir.glob("*.xlsx"))

    for pdf in pdfs:
        reader = PdfReader(str(pdf))
        encrypted = bool(reader.is_encrypted)

        wrong_ok = False
        correct_ok = False
        missing_ok = False

        if encrypted:
            wrong_reader = PdfReader(str(pdf))
            wrong_ok = bool(wrong_reader.decrypt(WRONG_PASSWORD))

            correct_reader = PdfReader(str(pdf))
            correct_ok = bool(correct_reader.decrypt(PASSWORD))

            missing_reader = PdfReader(str(pdf))
            missing_ok = bool(missing_reader.decrypt(""))

        print(
            {
                "file": pdf.name,
                "pdf_encrypted": encrypted,
                "pdf_missing_password_unlock": missing_ok,
                "pdf_wrong_password_unlock": wrong_ok,
                "pdf_correct_password_unlock": correct_ok,
            }
        )

    for office in offices:
        with office.open("rb") as fh:
            file = msoffcrypto.OfficeFile(fh)
            encrypted = file.is_encrypted()

        wrong_ok = False
        correct_ok = False
        missing_ok = False

        if encrypted:
            try:
                with office.open("rb") as fh:
                    wrong = msoffcrypto.OfficeFile(fh)
                    wrong.load_key(password=WRONG_PASSWORD)
                    wrong.decrypt(BytesIO())
                    wrong_ok = True
            except Exception:
                wrong_ok = False

            try:
                with office.open("rb") as fh:
                    missing = msoffcrypto.OfficeFile(fh)
                    missing.load_key(password="")
                    missing.decrypt(BytesIO())
                    missing_ok = True
            except Exception:
                missing_ok = False

            try:
                with office.open("rb") as fh:
                    ok = msoffcrypto.OfficeFile(fh)
                    ok.load_key(password=PASSWORD)
                    ok.decrypt(BytesIO())
                    correct_ok = True
            except Exception:
                correct_ok = False

        print(
            {
                "file": office.name,
                "office_encrypted": encrypted,
                "office_missing_password_unlock": missing_ok,
                "office_wrong_password_unlock": wrong_ok,
                "office_correct_password_unlock": correct_ok,
            }
        )


if __name__ == "__main__":
    run()
