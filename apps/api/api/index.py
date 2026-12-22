"""Vercel Python Serverless ASGI entrypoint for COMSATS FYP FastAPI backend."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure apps/api root is on sys.path when Vercel imports api/index.py
_API_ROOT = str(Path(__file__).resolve().parents[1])
if _API_ROOT not in sys.path:
    sys.path.insert(0, _API_ROOT)

from app.main import app  # noqa: E402, F401
