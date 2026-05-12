from pathlib import Path

import duckdb

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"


def run() -> None:
    candidates = list((CORPUS_DIR / "synthetic").glob("*.csv"))
    if not candidates:
        print("No CSV files found under spike/corpus/synthetic")
        return

    con = duckdb.connect(database=":memory:")
    for path in candidates:
        df = con.execute(
            "SELECT * FROM read_csv_auto(?, SAMPLE_SIZE=-1)", [str(path)]
        ).df()
        print({"file": path.name, "rows": len(df), "cols": len(df.columns)})


if __name__ == "__main__":
    run()
