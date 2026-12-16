"""Reads the JSON files in agent/config and agent/data. Values live there, never in code."""

import json
from functools import cache
from pathlib import Path
from typing import Any

AGENT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = AGENT_DIR / "config"
DATA_DIR = AGENT_DIR / "data"


@cache
def config(name: str) -> dict[str, Any]:
    """`config("jakim")` is agent/config/jakim.json."""
    return json.loads((CONFIG_DIR / f"{name}.json").read_text(encoding="utf-8"))


@cache
def data(name: str) -> list[dict[str, Any]]:
    """`data("zones")` is agent/data/zones.json."""
    return json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))
