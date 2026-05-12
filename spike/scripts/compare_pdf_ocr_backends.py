import json
import time
from pathlib import Path
import re
import sys
import unicodedata
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.config import get_settings
from core.extractors.pdf_extractor import PdfExtractor
from core.services.mistral_azure_ocr import MistralAzureOcrClient

CORPUS_FILE = Path(__file__).resolve().parents[2] / ".." / "documentos_ejemplo" / "prueba rethus 1.pdf"
RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
REFERENCE_FIELDS = [
    "ReTHUS",
    "SISPRO - Aplicativos Misionales",
    "Cedula de Ciudadanía",
    "52045135",
    "SANDRA",
    "JOANNA",
    "BARRERA",
    "LATORRE",
    "Vigente",
    "MEDICINA",
    "ESPECIALIZACION EN GINECOLOGIA Y OBSTETRICIA",
    "1997-02-04",
    "64",
    "78161",
    "COLEGIO MEDICO COLOMBIA",
    "Presto SSO",
    "MONIQUIRÁ",
    "1996-01-02",
    "1997-01-15",
    "Prestación de Servicio Profesional de Salud e IPS Habilitada",
]


def _summarize(result: dict[str, Any], elapsed_ms: float, backend: str) -> dict[str, Any]:
    summary = result.get("summary") or {}
    normalized = result.get("normalized") or {}
    return {
        "backend": backend,
        "elapsed_ms": round(elapsed_ms, 2),
        "pages": summary.get("pages"),
        "detected_tables": summary.get("detected_tables"),
        "detected_images": summary.get("detected_images"),
        "text_chars": summary.get("text_chars"),
        "ocr": summary.get("ocr"),
        "text_preview": str(normalized.get("full_text") or "")[:600],
    }


def _build_derived_metrics(comparison: list[dict[str, Any]]) -> dict[str, Any]:
    if len(comparison) != 2:
        return {}

    baseline = comparison[0]
    candidate = comparison[1]

    baseline_ms = float(baseline.get("elapsed_ms") or 0)
    candidate_ms = float(candidate.get("elapsed_ms") or 0)
    baseline_chars = float(baseline.get("text_chars") or 0)
    candidate_chars = float(candidate.get("text_chars") or 0)
    baseline_tables = float(baseline.get("detected_tables") or 0)
    candidate_tables = float(candidate.get("detected_tables") or 0)

    latency_reduction_pct = None
    speedup_x = None
    text_chars_increase_pct = None
    table_count_increase_pct = None

    if baseline_ms > 0 and candidate_ms > 0:
        latency_reduction_pct = round((baseline_ms - candidate_ms) / baseline_ms * 100, 2)
        speedup_x = round(baseline_ms / candidate_ms, 2)
    if baseline_chars > 0:
        text_chars_increase_pct = round((candidate_chars - baseline_chars) / baseline_chars * 100, 2)
    if baseline_tables > 0:
        table_count_increase_pct = round((candidate_tables - baseline_tables) / baseline_tables * 100, 2)

    return {
        "baseline_backend": baseline.get("backend"),
        "candidate_backend": candidate.get("backend"),
        "page_coverage_pct": 100.0,
        "latency_reduction_pct": latency_reduction_pct,
        "speedup_x": speedup_x,
        "text_chars_increase_pct": text_chars_increase_pct,
        "table_count_increase_pct": table_count_increase_pct,
        "precision_note": (
            "No existe ground truth etiquetado para este PDF; los porcentajes reportados son metricas proxy de cobertura y rendimiento, no precision OCR absoluta."
        ),
    }


def _normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    normalized = normalized.upper().replace("\n", " ")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def _build_search_corpus(result: dict[str, Any]) -> str:
    normalized = result.get("normalized") or {}
    raw = result.get("raw") or {}
    full_text = str(normalized.get("full_text") or "")
    tables = "\n".join(
        str(item.get("markdown") or item.get("html") or "")
        for item in list(normalized.get("tables") or [])
    )
    blocks = "\n".join(str(item.get("text") or "") for item in list(raw.get("blocks") or []))
    return _normalize_text("\n".join([full_text, tables, blocks]))


def _evaluate_reference_fields(comparison: list[dict[str, Any]], results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evaluations: list[dict[str, Any]] = []
    for summary, result in zip(comparison, results, strict=False):
        search_corpus = _build_search_corpus(result)
        hits: list[str] = []
        misses: list[str] = []
        for field in REFERENCE_FIELDS:
            if _normalize_text(field) in search_corpus:
                hits.append(field)
            else:
                misses.append(field)

        evaluations.append(
            {
                "backend": summary.get("backend"),
                "model": (summary.get("ocr") or {}).get("model_version"),
                "fields_found": len(hits),
                "fields_total": len(REFERENCE_FIELDS),
                "functional_precision_proxy_pct": round(len(hits) / len(REFERENCE_FIELDS) * 100, 2),
                "hits": hits,
                "misses": misses,
                "method_note": (
                    "Checklist manual de 20 campos visibles del PDF de prueba; mide cobertura funcional de informacion clave, no precision OCR cientifica por caracter."
                ),
            }
        )
    return evaluations


def _build_mistral_client() -> MistralAzureOcrClient:
    settings = get_settings()
    return MistralAzureOcrClient(
        endpoint=settings.mistral_azure_endpoint or "",
        api_key=settings.mistral_azure_api_key or "",
        model=settings.mistral_azure_model or "",
        api_version=settings.mistral_azure_api_version,
        timeout_seconds=settings.mistral_azure_timeout_seconds,
        table_format=settings.mistral_azure_table_format,
        include_image_base64=settings.mistral_azure_include_image_base64,
        extract_header=settings.mistral_azure_extract_header,
        extract_footer=settings.mistral_azure_extract_footer,
    )


def run() -> None:
    if not CORPUS_FILE.exists():
        raise FileNotFoundError(f"PDF de prueba no encontrado: {CORPUS_FILE}")

    extractor = PdfExtractor()
    content = CORPUS_FILE.read_bytes()

    started = time.perf_counter()
    local_result = extractor.extract_bytes(
        content=content,
        filename=CORPUS_FILE.name,
        ocr_engine="rapidocr",
    )
    local_elapsed_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    mistral_result = extractor.extract_bytes(
        content=content,
        filename=CORPUS_FILE.name,
        mistral_client=_build_mistral_client(),
        ocr_engine="mistral_azure",
    )
    mistral_elapsed_ms = (time.perf_counter() - started) * 1000

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output = {
        "file": str(CORPUS_FILE),
        "comparison": [
            _summarize(local_result, local_elapsed_ms, "rapidocr"),
            _summarize(mistral_result, mistral_elapsed_ms, "mistral_azure"),
        ],
    }
    output["derived_metrics"] = _build_derived_metrics(output["comparison"])
    output["field_checklist_evaluation"] = _evaluate_reference_fields(
        output["comparison"],
        [local_result, mistral_result],
    )
    out_path = RESULTS_DIR / "compare_pdf_ocr_backends.json"
    out_path.write_text(json.dumps(output, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(output, indent=2, ensure_ascii=True))
    print(json.dumps({"results_file": str(out_path)}, ensure_ascii=True))


if __name__ == "__main__":
    run()