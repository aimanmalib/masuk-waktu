"""Reads eval/eval.json and resolves the paths in it from the repository root."""

import json
from functools import cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


@cache
def settings() -> dict[str, Any]:
    return json.loads((ROOT / "eval" / "eval.json").read_text(encoding="utf-8"))


def path(name: str) -> Path:
    """`path("raw_dir")` is the absolute eval/raw."""
    return ROOT / settings()[name]
