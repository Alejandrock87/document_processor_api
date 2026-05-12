from __future__ import annotations

import base64
import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "spike" / "results"
REPORT_PATH = RESULTS_DIR / "e2e_docker_corpus_report.json"
BASE_URL = "http://127.0.0.1:8000"
PASSWORD = "Passw0rd!2026"


@dataclass
class CaseResult:
    name: str
    passed: bool
    details: dict[str, Any]


def _safe_json(response: httpx.Response) -> dict[str, Any] | None:
    try:
        return response.json()
    except Exception:
        return None


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, check=False)
    stdout_text = (proc.stdout or b"").decode("utf-8", errors="replace")
    stderr_text = (proc.stderr or b"").decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(
            json.dumps(
                {
                    "cmd": cmd,
                    "returncode": proc.returncode,
                    "stdout_tail": stdout_text[-1200:],
                    "stderr_tail": stderr_text[-1200:],
                },
                ensure_ascii=True,
            )
        )


def _wait_health(timeout_sec: int = 180) -> dict[str, Any]:
    deadline = time.time() + timeout_sec
    last_error = "unknown"
    with httpx.Client(timeout=10.0) as client:
        while time.time() < deadline:
            try:
                response = client.get(f"{BASE_URL}/health")
                if response.status_code == 200:
                    payload = response.json()
                    if payload.get("status") == "ok":
                        return payload
                last_error = f"http_{response.status_code}"
            except Exception as exc:  # pragma: no cover - network timing dependent
                last_error = str(exc)
            time.sleep(2)
    raise TimeoutError(f"/health did not become ready in time: {last_error}")


def _read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _case_octet_csv(client: httpx.Client, csv_path: Path) -> CaseResult:
    response = client.post(
        f"{BASE_URL}/extract",
        content=_read_bytes(csv_path),
        headers={
            "content-type": "application/octet-stream",
            "x-filename": csv_path.name,
        },
    )
    payload = _safe_json(response)
    result = (payload or {}).get("results", [{}])[0]
    passed = (
        response.status_code == 200
        and result.get("status") == "ok"
        and result.get("input", {}).get("detected_type") == "csv"
    )
    return CaseResult(
        "octet_csv",
        passed,
        {
            "http": response.status_code,
            "result": result,
            "raw_text_head": response.text[:500],
        },
    )


def _case_multipart_real_docs(client: httpx.Client, xlsx_path: Path, docx_path: Path) -> CaseResult:
    files = [
        ("files", (xlsx_path.name, _read_bytes(xlsx_path), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ("files", (docx_path.name, _read_bytes(docx_path), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
    ]
    response = client.post(f"{BASE_URL}/extract", files=files)
    payload = _safe_json(response)
    results = (payload or {}).get("results", [])
    statuses = [r.get("status") for r in results]
    detected = [r.get("input", {}).get("detected_type") for r in results]
    passed = response.status_code == 200 and statuses == ["ok", "ok"] and detected == ["xlsx", "docx"]
    return CaseResult(
        "multipart_real_docs",
        passed,
        {
            "http": response.status_code,
            "statuses": statuses,
            "detected": detected,
            "raw_text_head": response.text[:500],
        },
    )


def _case_json_protected_pdf(client: httpx.Client, pdf_path: Path, password: str | None, expected_status: str, name: str) -> CaseResult:
    content_b64 = base64.b64encode(_read_bytes(pdf_path)).decode("ascii")
    file_payload: dict[str, Any] = {
        "filename": pdf_path.name,
        "content_base64": content_b64,
    }
    if password is not None:
        file_payload["password"] = password

    response = client.post(f"{BASE_URL}/extract", json={"files": [file_payload]})
    payload = _safe_json(response)
    result = (payload or {}).get("results", [{}])[0]
    passed = response.status_code == 200 and result.get("status") == expected_status
    return CaseResult(
        name,
        passed,
        {
            "http": response.status_code,
            "result": result,
            "raw_text_head": response.text[:500],
        },
    )


def _case_json_protected_xlsx(client: httpx.Client, xlsx_path: Path) -> CaseResult:
    content_b64 = base64.b64encode(_read_bytes(xlsx_path)).decode("ascii")
    payload = {
        "files": [
            {
                "filename": xlsx_path.name,
                "content_base64": content_b64,
                "password": PASSWORD,
            }
        ]
    }
    response = client.post(f"{BASE_URL}/extract", json=payload)
    payload = _safe_json(response)
    result = (payload or {}).get("results", [{}])[0]
    passed = response.status_code == 200 and result.get("status") == "ok" and result.get("input", {}).get("unlocked") is True
    return CaseResult(
        "json_protected_xlsx_correct_password",
        passed,
        {
            "http": response.status_code,
            "result": result,
            "raw_text_head": response.text[:500],
        },
    )


def run() -> int:
    corpus = ROOT / "spike" / "corpus"
    synthetic_csv = corpus / "synthetic" / "synthetic_utf8.csv"
    real_xlsx = corpus / "real" / "PRUEBAS_Informe de Entrega.xlsx"
    real_docx = corpus / "real" / "PRUEBAS_Especificacion_Funcional.docx"
    protected_pdf = corpus / "protected" / "protected_sample.pdf"
    protected_xlsx = corpus / "protected" / "protected_sample.xlsx"

    required = [synthetic_csv, real_xlsx, real_docx, protected_pdf, protected_xlsx]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing corpus files: {missing}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    health_payload: dict[str, Any] = {}
    cases: list[CaseResult] = []

    _run(["docker", "compose", "up", "--build", "-d"])
    try:
        health_payload = _wait_health()

        with httpx.Client(timeout=60.0) as client:
            cases.append(_case_octet_csv(client, synthetic_csv))
            cases.append(_case_multipart_real_docs(client, real_xlsx, real_docx))
            cases.append(
                _case_json_protected_pdf(
                    client,
                    protected_pdf,
                    password=None,
                    expected_status="needs_password",
                    name="json_protected_pdf_missing_password",
                )
            )
            cases.append(
                _case_json_protected_pdf(
                    client,
                    protected_pdf,
                    password="wrong-pass",
                    expected_status="invalid_password",
                    name="json_protected_pdf_wrong_password",
                )
            )
            cases.append(
                _case_json_protected_pdf(
                    client,
                    protected_pdf,
                    password=PASSWORD,
                    expected_status="ok",
                    name="json_protected_pdf_correct_password",
                )
            )
            cases.append(_case_json_protected_xlsx(client, protected_xlsx))
    finally:
        _run(["docker", "compose", "down"])

    passed = sum(1 for c in cases if c.passed)
    failed = [c for c in cases if not c.passed]

    report = {
        "timestamp_epoch": int(time.time()),
        "base_url": BASE_URL,
        "health": health_payload,
        "cases_total": len(cases),
        "cases_passed": passed,
        "cases_failed": len(failed),
        "cases": [
            {
                "name": c.name,
                "passed": c.passed,
                "details": c.details,
            }
            for c in cases
        ],
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps({"report": str(REPORT_PATH), "passed": passed, "total": len(cases)}, ensure_ascii=True))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run())
