"""Vercel entry point: serves the TalentFlow API (talentflow-fullstack/backend) as a Python function.

vercel.json sends every /api/* and /health* request here; FastAPI sees the original path.
"""

import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "talentflow-fullstack" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app import startup  # noqa: E402
from app.main import app  # noqa: E402

try:
    startup.prepare()
except Exception:
    logging.getLogger("talentflow.startup").exception(
        "Could not prepare the database. Check DATABASE_URL and the database's status."
    )
    raise

__all__ = ["app"]
