"""Google Gemini provider — gemini-2.0-flash, gemini-1.5-pro, gemini-1.5-flash, etc.

Uses the current google-genai SDK (google-generativeai is deprecated/EOL).
"""
from __future__ import annotations

import json
from typing import Optional

from google import genai
from google.genai import types

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT_WITH_SCHEMA, build_user_message, parse_analysis


class GeminiProvider(AIProvider):
    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        self._client = genai.Client(api_key=api_key)
        self._model_name = model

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

        response = self._client.models.generate_content(
            model=self._model_name,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT_WITH_SCHEMA,
                response_mime_type="application/json",
                temperature=0,
            ),
        )

        if not response.text:
            raise RuntimeError("Gemini returned an empty response")

        if verbose and response.usage_metadata:
            u = response.usage_metadata
            print(
                f"  Tokens — input: {u.prompt_token_count}, "
                f"output: {u.candidates_token_count}"
            )

        return parse_analysis(json.loads(response.text), transcript.meeting_id)
