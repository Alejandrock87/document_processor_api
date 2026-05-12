from pydantic import BaseModel


class ExtractionResponse(BaseModel):
    request_id: str
    schema_version: str = "3.0.0"
    results: list[dict]
