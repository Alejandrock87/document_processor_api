from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.main import app


def run() -> None:
    target = Path(__file__).resolve().parents[1] / "docs" / "api_examples" / "openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = app.openapi()
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    print({"openapi": str(target)})


if __name__ == "__main__":
    run()
