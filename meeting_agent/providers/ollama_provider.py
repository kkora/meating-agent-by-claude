"""Ollama provider — local models via Ollama's OpenAI-compatible API.

Requires Ollama running locally: https://ollama.com
Pull a model first:
    ollama pull llama3.2
    ollama pull qwen2.5:7b
    ollama pull mistral
    ollama pull phi3

Default base URL: http://localhost:11434/v1
Override with OLLAMA_BASE_URL in .env to point at a remote Ollama host.
"""
from __future__ import annotations

import json
from typing import Optional

from openai import OpenAI, APIConnectionError

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from .base import AIProvider, SYSTEM_PROMPT_WITH_SCHEMA, build_user_message, parse_analysis

_DEFAULT_BASE_URL = "http://localhost:11434/v1"


class OllamaProvider(AIProvider):
    """Uses the OpenAI SDK pointed at a local (or remote) Ollama server."""

    def __init__(
        self,
        model: str = "llama3.2",
        base_url: str = _DEFAULT_BASE_URL,
    ) -> None:
        self._client = OpenAI(
            base_url=base_url,
            api_key="ollama",  # required by the SDK client; Ollama ignores it
        )
        self._model = model
        self._base_url = base_url

    @property
    def provider_name(self) -> str:
        return "ollama"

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
            print(f"  [{self}] Sending {len(transcript.full_text):,} chars to {self._base_url}...")

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_WITH_SCHEMA},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0,
            )
        except APIConnectionError:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self._base_url}. "
                "Is Ollama running? Start it with: ollama serve"
            )
        except Exception:
            # Some older / smaller models don't support json_object — retry without it
            try:
                response = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT_WITH_SCHEMA},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=0,
                )
            except APIConnectionError:
                raise RuntimeError(
                    f"Cannot connect to Ollama at {self._base_url}. "
                    "Is Ollama running? Start it with: ollama serve"
                )

        content = response.choices[0].message.content
        if not content:
            raise RuntimeError(f"Ollama/{self._model} returned empty content")

        if verbose and response.usage:
            u = response.usage
            print(f"  Tokens — input: {u.prompt_tokens}, output: {u.completion_tokens}")

        # Strip markdown code fences if the model wrapped JSON in ```json ... ```
        text = content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        if verbose:
            preview = text[:300] + ("..." if len(text) > 300 else "")
            print(f"  Raw response preview: {preview}")

        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Ollama/{self._model} returned invalid JSON: {exc}\n"
                f"Response preview: {text[:500]}\n"
                "Try a larger or more capable model, e.g. --model qwen2.5:14b"
            ) from exc

        return parse_analysis(raw, transcript.meeting_id)
