"""Google Gemini provider — gemini-1.5-pro, gemini-1.5-flash, gemini-2.0-flash, etc."""
from __future__ import annotations

import json
from typing import Optional

import google.generativeai as genai

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT_WITH_SCHEMA, build_user_message, parse_analysis


class GeminiProvider(AIProvider):
    def __init__(self, api_key: str, model: str = "gemini-1.5-pro") -> None:
        genai.configure(api_key=api_key)
        self._model_name = model
        self._model = genai.GenerativeModel(
            model_name=model,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
                temperature=0,
            ),
            system_instruction=SYSTEM_PROMPT_WITH_SCHEMA,
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def analyze(
        self,
        transcript: Transcript,
        meeting_title: str = "Meeting",
        participants: Optional[list[str]] = None,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        user_content = build_user_message(transcript, meeting_title, participants or [])

        if verbose:
            print(f"  [{self}] Sending {len(transcript.full_text):,} chars...")

        response = self._model.generate_content(user_content)

        if not response.text:
            raise RuntimeError("Gemini returned an empty response")

        if verbose and hasattr(response, "usage_metadata"):
            u = response.usage_metadata
            print(
                f"  Tokens — input: {u.prompt_token_count}, "
                f"output: {u.candidates_token_count}"
            )

        return parse_analysis(json.loads(response.text), transcript.meeting_id)
