from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, HttpUrl, Field

from app.services.youtube_service import get_transcript_from_url
from app.services.gemini_service import generate_quiz


class QuizRequest(BaseModel):
    youtube_url: HttpUrl = Field(..., description="YouTube video URL")
    transcript: Optional[str] = Field(None, description="Optional transcript to use instead of fetching from YouTube")
    num_questions: int = Field(5, ge=1, le=10, description="Number of quiz questions")
    include_transcript: bool = Field(True, description="Include transcript in response")


class QuizItem(BaseModel):
    question: str
    options: List[str]
    answer_index: int
    explanation: Optional[str] = None


class QuizResponse(BaseModel):
    quiz: List[QuizItem]
    transcript: Optional[str] = None


router = APIRouter()


@router.post("/generate", response_model=QuizResponse)
def generate_quiz_endpoint(payload: QuizRequest) -> QuizResponse:
    transcript: Optional[str]
    if payload.transcript and payload.transcript.strip():
        transcript = payload.transcript.strip()
    else:
        transcript = get_transcript_from_url(str(payload.youtube_url))
    if not transcript or not transcript.strip():
        raise HTTPException(status_code=400, detail="Could not retrieve transcript for the provided video. If available, include a transcript in the request payload.")

    quiz_items = generate_quiz(transcript, num_questions=payload.num_questions)
    if not isinstance(quiz_items, list) or len(quiz_items) == 0:
        raise HTTPException(status_code=502, detail="Failed to generate quiz. Try again later.")

    response: QuizResponse = QuizResponse(quiz=quiz_items, transcript=transcript if payload.include_transcript else None)
    return response
