from core.extractors.csv_extractor import CsvExtractor


def test_csv_extractor_extracts_rows_and_columns() -> None:
    extractor = CsvExtractor()
    data = b"id,name,total\n1,Ana,100\n2,Luis,200\n"

    result = extractor.extract_bytes(data, filename="sample.csv")

    assert result["summary"]["rows"] == 2
    assert result["summary"]["columns"] == 3
    assert result["raw"]["table"]["columns"] == ["id", "name", "total"]
    assert result["normalized"]["tables"][0]["rows"][0]["name"] == "Ana"
