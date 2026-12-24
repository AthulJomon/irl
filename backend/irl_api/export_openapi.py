"""Write the OpenAPI file: python -m irl_api.export_openapi [path]."""

import json
import sys
from pathlib import Path

from .main import create_app


def render() -> str:
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "openapi.json")
    out.write_text(render())
    print(f"wrote {out}")
