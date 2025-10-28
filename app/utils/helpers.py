from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse, parse_qs


def extract_youtube_video_id(url: str) -> Optional[str]:
    """Extract the YouTube video ID from a variety of URL formats.

    Supports:
    - https://www.youtube.com/watch?v=VIDEO_ID
    - https://youtu.be/VIDEO_ID
    - https://www.youtube.com/shorts/VIDEO_ID
    - https://www.youtube.com/embed/VIDEO_ID
    """
    try:
        parsed = urlparse(url)
        if parsed.hostname in {"youtu.be"}:
            return parsed.path.lstrip("/") or None

        if parsed.hostname and "youtube" in parsed.hostname:
            # watch?v=VIDEO_ID
            if parsed.path == "/watch":
                v = parse_qs(parsed.query).get("v", [None])[0]
                return v
            # /shorts/VIDEO_ID or /embed/VIDEO_ID
            m = re.match(r"^/(shorts|embed)/([a-zA-Z0-9_-]{6,})", parsed.path)
            if m:
                return m.group(2)
    except Exception:
        return None

    # Fallback: look for a raw 11-char pattern
    m = re.search(r"([a-zA-Z0-9_-]{11})", url)
    return m.group(1) if m else None


def condense_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
