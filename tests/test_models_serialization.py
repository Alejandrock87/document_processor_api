from __future__ import annotations

from core.models.input_schemas import ExtractionOptions, FileInput, ProcessRequest
from core.models.output_schemas import ExtractionResponse


def test_input_models_serialize_and_deserialize() -> None:
    payload = ProcessRequest(
        files=[FileInput(filename="a.csv", content_base64="YQ==", password="p")],
        options=ExtractionOptions(response_mode="full", extraction_mode="fidelity"),
    )

    as_json = payload.model_dump_json()
    rebuilt = ProcessRequest.model_validate_json(as_json)

    assert rebuilt.files[0].filename == "a.csv"
    assert rebuilt.files[0].password == "p"
    assert rebuilt.options.extraction_mode == "fidelity"


def test_output_model_serialize_and_deserialize() -> None:
    response = ExtractionResponse(
        request_id="req-1",
        results=[{"status": "ok", "input": {"filename": "f.csv"}}],
    )

    as_json = response.model_dump_json()
    rebuilt = ExtractionResponse.model_validate_json(as_json)

    assert rebuilt.request_id == "req-1"
    assert rebuilt.schema_version == "3.0.0"
    assert rebuilt.results[0]["status"] == "ok"
