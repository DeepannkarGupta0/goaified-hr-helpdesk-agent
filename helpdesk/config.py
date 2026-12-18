"""Tiny config loader (stdlib only). Reads .env from the project root if present."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "helpdesk.db"
POLICY_DIR = ROOT / "docs" / "policies"


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def offline_mode() -> bool:
    if env("HELPDESK_OFFLINE", "").lower() in ("1", "true", "yes"):
        return True
    return not bool(env("OPENAI_API_KEY"))
