from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv


@dataclass
class Settings:
    gemini_api_key: str
    gemini_model: str = "gemini-2.0-flash"


def get_settings() -> Settings:
    # Load from .env if present
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
    return Settings(gemini_api_key=api_key, gemini_model=model)


settings = get_settings()
