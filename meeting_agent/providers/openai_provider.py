"""OpenAI provider — GPT-4o, GPT-4o-mini, o1, etc."""
from __future__ import annotations

import json
from typing import Optional

from openai import OpenAI

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT_WITH_SCHEMA, build_user_message, parse_analysis


class OpenAIProvider(AIProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o") -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model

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

        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_WITH_SCHEMA},
                {"role": "user", "content": user_content},
            ],
            # JSON mode guarantees valid JSON output; schema is described in system prompt
            response_format={"type": "json_object"},
            temperature=0,
        )

        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("OpenAI returned empty content")

        if verbose:
            u = response.usage
            print(f"  Tokens — input: {u.prompt_tokens}, output: {u.completion_tokens}")

        return parse_analysis(json.loads(content), transcript.meeting_id)
