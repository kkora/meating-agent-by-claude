"""Anthropic Claude provider — prompt caching + native structured output."""
from __future__ import annotations

import json
from typing import Optional

import anthropic

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT, ANALYSIS_SCHEMA, build_user_message, parse_analysis


class AnthropicProvider(AIProvider):
    def __init__(self, api_key: str, model: str = "claude-opus-4-8") -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    @property
    def provider_name(self) -> str:
        return "claude"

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

        response = self._client.messages.create(
            model=self._model,
            max_tokens=8192,
            thinking={"type": "adaptive"},
            output_config={
                "effort": "high",
                "format": {"type": "json_schema", "schema": ANALYSIS_SCHEMA},
            },
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    # Cache stable system prompt — ~90% token savings on repeated calls
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_content}],
        )

        text_block = next((b for b in response.content if b.type == "text"), None)
        if not text_block:
            raise RuntimeError("Claude returned no text content")

        if verbose:
            u = response.usage
            print(
                f"  Tokens — input: {u.input_tokens}, "
                f"cache_read: {u.cache_read_input_tokens or 0}, "
                f"cache_write: {u.cache_creation_input_tokens or 0}, "
                f"output: {u.output_tokens}"
            )

        return parse_analysis(json.loads(text_block.text), transcript.meeting_id)
