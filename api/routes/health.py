from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, object]:
    settings = getattr(request.app.state, "settings", None)
    return {
        "status": "ok",
        "libmagic_available": bool(getattr(request.app.state, "libmagic_available", False)),
        "docling_ready": bool(getattr(request.app.state, "docling_ready", False)),
        "mistral_azure_ready": bool(getattr(request.app.state, "mistral_azure_ready", False)),
        "mistral_azure_configured": bool(
            getattr(settings, "mistral_azure_endpoint", None)
            and getattr(settings, "mistral_azure_api_key", None)
            and getattr(settings, "mistral_azure_model", None)
        ),
        "max_file_size_bytes": getattr(settings, "max_file_size_bytes", None),
        "max_files_per_request": getattr(settings, "max_files_per_request", None),
        "request_timeout_seconds": getattr(settings, "request_timeout_seconds", None),
        "default_ocr_backend": getattr(settings, "default_ocr_backend", None),
    }
