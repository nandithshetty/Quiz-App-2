from __future__ import annotations

import json
import re
from typing import List, Dict, Any

import requests

from app.config import settings
from app.services.text_service import clean_text


GEMINI_ENDPOINT_TMPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def _ensure_configured() -> None:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Please configure it in your .env file.")


def _build_prompt(transcript: str, num_questions: int) -> str:
    return (
        "You are a helpful quiz generator. Based on the provided transcript, "
        "produce a multiple-choice quiz in strict JSON only (no extra text).\n\n"
        "Requirements:\n"
        f"- Exactly {num_questions} questions.\n"
        "- Each question has 4 plausible options.\n"
        "- Include 'answer_index' as 0-3 for the correct option.\n"
        "- Include a short 'explanation' for the correct answer.\n\n"
        "Output JSON schema example (array of objects):\n"
        "[{\n"
        "  \"question\": \"...\",\n"
        "  \"options\": [\"...\", \"...\", \"...\", \"...\"],\n"
        "  \"answer_index\": 1,\n"
        "  \"explanation\": \"...\"\n"
        "}]\n\n"
        "Transcript:\n" + transcript
    )


def _parse_json_response(text: str) -> List[Dict[str, Any]]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\[\s*\{[\s\S]*\}\s*\])", text)
        if m:
            return json.loads(m.group(1))
        raise


def _call_gemini_json(prompt: str) -> str:
    url = GEMINI_ENDPOINT_TMPL.format(model=settings.gemini_model)
    headers = {
        "Content-Type": "application/json",
        "X-goog-api-key": settings.gemini_api_key,
    }
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "response_mime_type": "application/json",
        },
    }
    resp = requests.post(url, headers=headers, json=body, timeout=60)
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        raise RuntimeError(f"Unexpected Gemini response shape: {data}") from e
    return text


def generate_quiz(transcript: str, num_questions: int = 5) -> List[Dict[str, Any]]:
    _ensure_configured()
    prompt = _build_prompt(clean_text(transcript), num_questions)
    text = _call_gemini_json(prompt)
    items = _parse_json_response(text)

    normalized: List[Dict[str, Any]] = []
    for item in items:
        q = {
            "question": str(item.get("question", "")).strip(),
            "options": list(item.get("options", []))[:4],
            "answer_index": int(item.get("answer_index", 0)),
            "explanation": str(item.get("explanation", "")).strip() or None,
        }
        while len(q["options"]) < 4:
            q["options"].append("")
        if q["answer_index"] < 0 or q["answer_index"] > 3:
            q["answer_index"] = 0
        normalized.append(q)

    if len(normalized) > num_questions:
        normalized = normalized[:num_questions]

    return normalized
