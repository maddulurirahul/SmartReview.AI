"""Shared project settings."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env", override=False)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "").strip()
PRODUCT_SEARCH_TIMEOUT_SECONDS = int(
    os.getenv("PRODUCT_SEARCH_TIMEOUT_SECONDS", "15")
)

if OLLAMA_TIMEOUT_SECONDS <= 0:
    raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a positive integer.")
if PRODUCT_SEARCH_TIMEOUT_SECONDS <= 0:
    raise ValueError("PRODUCT_SEARCH_TIMEOUT_SECONDS must be a positive integer.")
