def resolve_extractor(detected_type: str) -> str:
    routes = {
        "pdf": "pdf_extractor",
        "docx": "docx_extractor",
        "xlsx": "xlsx_extractor",
        "xlsm": "xlsx_extractor",
        "xls": "xls_extractor",
        "csv": "csv_extractor",
    }
    return routes.get(detected_type, "unsupported")
