import json
import time
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    RapidOcrOptions,
    TableFormerMode,
)
from docling.document_converter import DocumentConverter, PdfFormatOption

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"
RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"


def _build_converter(engine: str, table_mode: str) -> DocumentConverter:
    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = True

    if table_mode == "accurate":
        setattr(pipeline_options.table_structure_options, "mode", TableFormerMode.ACCURATE)

    if engine == "rapidocr":
        pipeline_options.ocr_options = RapidOcrOptions()
    else:
        raise ValueError(f"Unsupported engine: {engine}")

    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )


def _safe_markdown(doc: Any) -> str:
    if hasattr(doc, "export_to_markdown"):
        return str(doc.export_to_markdown())
    if hasattr(doc, "export_to_text"):
        return str(doc.export_to_text())
    return ""


def _collect_metrics(result: Any, elapsed_ms: float, file_name: str, phase: str) -> dict[str, Any]:
    doc = result.document
    markdown = _safe_markdown(doc)
    table_count = len(getattr(doc, "tables", []) or [])
    page_count = len(getattr(doc, "pages", []) or [])

    # Keep a short preview for manual quality comparison.
    preview = markdown[:400].replace("\n", " ")

    return {
        "file": file_name,
        "phase": phase,
        "elapsed_ms": round(elapsed_ms, 2),
        "pages": page_count,
        "tables_detected": table_count,
        "text_chars": len(markdown),
        "text_preview": preview,
    }


def run() -> None:
    scanned = CORPUS_DIR / "real" / "prueba rethus 1.pdf"
    digital = CORPUS_DIR / "synthetic" / "synthetic_digital_table.pdf"

    if not scanned.exists():
        raise FileNotFoundError(f"Scanned PDF not found: {scanned}")
    if not digital.exists():
        raise FileNotFoundError(f"Digital PDF not found: {digital}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for table_mode in ("default", "accurate"):
        for engine in ("rapidocr",):
            try:
                converter = _build_converter(engine, table_mode)

                # Cold-start run on scanned PDF.
                started = time.perf_counter()
                cold_result = converter.convert(str(scanned))
                cold_elapsed_ms = (time.perf_counter() - started) * 1000
                cold_metrics = _collect_metrics(cold_result, cold_elapsed_ms, scanned.name, "cold_start")

                # Warm runs for both scanned and digital PDFs.
                started = time.perf_counter()
                scanned_warm_result = converter.convert(str(scanned))
                scanned_warm_elapsed_ms = (time.perf_counter() - started) * 1000
                scanned_warm_metrics = _collect_metrics(
                    scanned_warm_result,
                    scanned_warm_elapsed_ms,
                    scanned.name,
                    "warm",
                )

                started = time.perf_counter()
                digital_result = converter.convert(str(digital))
                digital_elapsed_ms = (time.perf_counter() - started) * 1000
                digital_metrics = _collect_metrics(digital_result, digital_elapsed_ms, digital.name, "warm")

                run_record = {
                    "engine": engine,
                    "table_mode": table_mode,
                    "records": [cold_metrics, scanned_warm_metrics, digital_metrics],
                }
                results.append(run_record)

                print(
                    {
                        "engine": engine,
                        "table_mode": table_mode,
                        "cold_start_ms": cold_metrics["elapsed_ms"],
                        "warm_scanned_ms": scanned_warm_metrics["elapsed_ms"],
                        "warm_digital_ms": digital_metrics["elapsed_ms"],
                        "digital_tables": digital_metrics["tables_detected"],
                        "digital_text_chars": digital_metrics["text_chars"],
                    }
                )
            except Exception as exc:
                error_record = {
                    "engine": engine,
                    "table_mode": table_mode,
                    "error": str(exc),
                    "records": [],
                }
                results.append(error_record)
                print({"engine": engine, "table_mode": table_mode, "error": str(exc)})

    out_path = RESULTS_DIR / "benchmark_ocr_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=True), encoding="utf-8")
    print({"results_file": str(out_path), "runs": len(results)})


if __name__ == "__main__":
    run()
