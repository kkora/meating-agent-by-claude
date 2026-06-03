"""OpenRouter provider — 100+ models via one OpenAI-compatible endpoint.

Model strings: "anthropic/claude-opus-4-8", "openai/gpt-4o",
               "google/gemini-pro", "meta-llama/llama-3.1-70b-instruct", …
Full list: https://openrouter.ai/models
"""
from __future__ import annotations

import json
from typing import Optional

from openai import OpenAI

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT_WITH_SCHEMA, build_user_message, parse_analysis

_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider(AIProvider):
    """Uses the OpenAI SDK pointed at OpenRouter's API."""

    def __init__(self, api_key: str, model: str = "anthropic/claude-opus-4-8") -> None:
        self._client = OpenAI(api_key=api_key, base_url=_BASE_URL)
        self._model = model

    @property
    def provider_name(self) -> str:
        return "openrouter"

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

        # json_object mode — not all OpenRouter models support it, so we
        # fall back to plain text and rely on the prompt schema description
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_WITH_SCHEMA},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
            )
        except Exception:
            # Fallback: no response_format (model doesn't support JSON mode)
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_WITH_SCHEMA},
                    {"role": "user", "content": user_content},
                ],
            )

        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("OpenRouter returned empty content")

        if verbose and response.usage:
            u = response.usage
            print(f"  Tokens — input: {u.prompt_tokens}, output: {u.completion_tokens}")

        # Strip markdown fences if model wrapped JSON in ```json ... ```
        text = content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        return parse_analysis(json.loads(text), transcript.meeting_id)
