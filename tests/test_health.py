from fastapi.testclient import TestClient

from api.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "libmagic_available" in body
    assert "docling_ready" in body
    assert "mistral_azure_ready" in body
    assert "mistral_azure_configured" in body
    assert isinstance(body["max_file_size_bytes"], int)
    assert isinstance(body["max_files_per_request"], int)
    assert isinstance(body["request_timeout_seconds"], int)
    assert isinstance(body["default_ocr_backend"], str)
