from pydantic import BaseModel


class ExtractionOptions(BaseModel):
    response_mode: str = "full"
    extraction_mode: str = "fidelity"


class FileInput(BaseModel):
    filename: str
    content_base64: str | None = None
    password: str | None = None


class ProcessRequest(BaseModel):
    files: list[FileInput]
    options: ExtractionOptions = ExtractionOptions()
