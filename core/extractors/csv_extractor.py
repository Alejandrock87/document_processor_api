from __future__ import annotations

from pathlib import Path
import tempfile
import os

import duckdb

from core.extractors.base import BaseExtractor


def _guess_delimiter(sample: str) -> str:
    candidates = [",", ";", "\t", "|"]
    scores = {d: sample.count(d) for d in candidates}
    return max(scores, key=scores.get)


class CsvExtractor(BaseExtractor):
    def extract(self, path: str, options: dict | None = None) -> dict:
        del options
        file_path = Path(path)
        raw_text = file_path.read_text(encoding="utf-8", errors="replace")
        first_line = raw_text.splitlines()[0] if raw_text.splitlines() else ""
        delimiter = _guess_delimiter(first_line) if first_line else ","

        con = duckdb.connect(database=":memory:")
        try:
            rel = con.execute(
                "SELECT * FROM read_csv_auto(?, SAMPLE_SIZE=-1)", [str(file_path)]
            )
            columns = [col[0] for col in rel.description]
            rows = rel.fetchall()
        finally:
            con.close()

        normalized_rows: list[dict[str, object]] = []
        for row in rows:
            normalized_rows.append(dict(zip(columns, row)))

        return {
            "raw": {
                "table": {
                    "columns": columns,
                    "rows": rows,
                    "dialect": {
                        "delimiter": delimiter,
                    },
                    "encoding": "utf-8",
                    "header_detected": True,
                }
            },
            "normalized": {
                "tables": [
                    {
                        "table_id": "csv_table_0",
                        "headers": columns,
                        "rows": normalized_rows,
                    }
                ]
            },
            "summary": {
                "rows": len(rows),
                "columns": len(columns),
            },
        }

    def extract_bytes(self, content: bytes, filename: str = "upload.csv") -> dict:
        suffix = Path(filename).suffix or ".csv"
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(content)
            return self.extract(tmp_path)
        finally:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
