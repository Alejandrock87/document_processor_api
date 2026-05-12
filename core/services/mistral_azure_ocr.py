from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any
from urllib import error, parse, request


class MistralAzureConfigError(RuntimeError):
    pass


class MistralAzureOcrError(RuntimeError):
    pass


class MistralAzureOcrClient:
    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        model: str,
        api_version: str = "2024-05-01-preview",
        timeout_seconds: int = 180,
        table_format: str = "markdown",
        include_image_base64: bool = False,
        extract_header: bool = False,
        extract_footer: bool = False,
    ) -> None:
        endpoint_value = endpoint.strip()
        api_key_value = api_key.strip()
        model_value = model.strip()

        if not endpoint_value:
            raise MistralAzureConfigError("missing_mistral_azure_endpoint")
        if not api_key_value:
            raise MistralAzureConfigError("missing_mistral_azure_api_key")
        if not model_value:
            raise MistralAzureConfigError("missing_mistral_azure_model")

        self.endpoint = endpoint_value
        self.api_key = api_key_value
        self.model = model_value
        self.api_version = api_version.strip() or "2024-05-01-preview"
        self.timeout_seconds = timeout_seconds
        self.table_format = table_format
        self.include_image_base64 = include_image_base64
        self.extract_header = extract_header
        self.extract_footer = extract_footer

    def process_pdf_file(self, path: str) -> dict[str, Any]:
        content = Path(path).read_bytes()
        return self.process_pdf_bytes(content=content, filename=Path(path).name)

    def process_pdf_bytes(self, *, content: bytes, filename: str) -> dict[str, Any]:
        document_url = self._build_data_url(content)
        payload = {
            "model": self.model,
            "document": {
                "type": "document_url",
                "document_url": document_url,
                "document_name": filename,
            },
            "include_image_base64": self.include_image_base64,
            "table_format": self.table_format,
            "extract_header": self.extract_header,
            "extract_footer": self.extract_footer,
        }
        return self._post_json(payload)

    def _build_url(self) -> str:
        parsed = parse.urlparse(self.endpoint)
        query_items = parse.parse_qsl(parsed.query, keep_blank_values=True)
        query_map = {key: value for key, value in query_items}
        query_map.setdefault("api-version", self.api_version)
        return parse.urlunparse(parsed._replace(query=parse.urlencode(query_map)))

    def _build_data_url(self, content: bytes) -> str:
        encoded = base64.b64encode(content).decode("ascii")
        return f"data:application/pdf;base64,{encoded}"

    def _post_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        req = request.Request(
            self._build_url(),
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                raw = response.read().decode("utf-8")
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise MistralAzureOcrError(
                f"mistral_azure_request_failed status={exc.code} detail={detail}"
            ) from exc
        except error.URLError as exc:
            raise MistralAzureOcrError(f"mistral_azure_connection_failed: {exc.reason}") from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MistralAzureOcrError("mistral_azure_invalid_json_response") from exc

        if not isinstance(data, dict):
            raise MistralAzureOcrError("mistral_azure_invalid_response_shape")
        return data