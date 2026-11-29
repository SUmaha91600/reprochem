"""Settings of the Auditor, read from config.yaml (section `auditor`).

Importing this module also points app/pipeline.py at the local MLX student,
so it must be imported before app.pipeline anywhere the Auditor extracts.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "agentic" / "results"
load_dotenv(ROOT / ".env")   # keys stay in the environment; nothing here reads or prints them


@lru_cache(maxsize=1)
def config() -> dict:
    """The whole `auditor` section of config.yaml."""
    with open(ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)["auditor"]


def use_local_student() -> None:
    """Point app/pipeline.py at the MLX student, unless the caller chose another model.

    app/pipeline.py reads these variables when it is imported, so this runs first.
    """
    ex = config()["extraction"]
    os.environ.setdefault("REPROCHEM_BASE_URL", ex["base_url"])
    os.environ.setdefault("REPROCHEM_MODEL", str(ROOT / ex["name"]))
    os.environ.setdefault("REPROCHEM_API_KEY_ENV", "none")
    os.environ.setdefault("REPROCHEM_ADAPTER", str(ROOT / ex["adapter"]))


def agent_models() -> list[dict]:
    """Primary agent model first, then the fallbacks, each a dict with base_url, name, api_key_env."""
    route = os.environ.get("REPROCHEM_AUDITOR_ROUTE", "groq")
    primary = dict(config()["model_openrouter" if route == "openrouter" else "model"])
    for key, env in (("base_url", "BASE_URL"), ("name", "MODEL"), ("api_key_env", "API_KEY_ENV")):
        primary[key] = os.environ.get(f"REPROCHEM_AUDITOR_{env}", primary[key])
    return [primary, *[dict(f) for f in config().get("fallbacks", [])]]


def budgets() -> dict:
    """max_steps, max_tokens, max_seconds and max_searches per task."""
    return dict(config()["budgets"])


use_local_student()
