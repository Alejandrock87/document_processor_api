import zipfile


def inspect_ooxml(path: str) -> dict:
    if not zipfile.is_zipfile(path):
        return {"is_ooxml": False}
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
    return {
        "is_ooxml": "[Content_Types].xml" in names,
        "has_word": any(n.startswith("word/") for n in names),
        "has_xl": any(n.startswith("xl/") for n in names),
        "has_vba": "xl/vbaProject.bin" in names,
    }
