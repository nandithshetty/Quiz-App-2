from __future__ import annotations

from typing import Optional
from app.utils.helpers import condense_whitespace


def clean_text(text: str, max_chars: Optional[int] = 30000) -> str:
    """Basic cleanup and optional truncation to keep prompts compact.

    Gemini 1.5 can accept long contexts; we still trim extremely long inputs for latency.
    """
    cleaned = condense_whitespace(text)
    if max_chars and len(cleaned) > max_chars:
        # Keep the start; reasonably representative summary slice
        return cleaned[:max_chars]
    return cleaned
