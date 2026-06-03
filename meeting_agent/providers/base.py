"""Shared types, prompt templates, schema, and provider factory."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Optional

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis, MeetingNotes, ActionItem, TodoItem

# ---------------------------------------------------------------------------
# JSON schema (enforced by Anthropic; described in prompt for others)
# ---------------------------------------------------------------------------

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "meeting_id": {"type": "string"},
        "notes": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "key_points": {"type": "array", "items": {"type": "string"}},
                "decisions": {"type": "array", "items": {"type": "string"}},
                "open_questions": {"type": "array", "items": {"type": "string"}},
                "next_meeting_topics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary", "key_points", "decisions", "open_questions", "next_meeting_topics"],
            "additionalProperties": False,
        },
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {"type": "string"},
                    "owner": {"type": "string"},
                    "deadline": {"type": ["string", "null"]},
                    "context": {"type": ["string", "null"]},
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["action", "owner", "priority"],
                "additionalProperties": False,
            },
        },
        "todos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "task": {"type": "string"},
                    "assignee": {"type": ["string", "null"]},
                    "due_date": {"type": ["string", "null"]},
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                    "related_topic": {"type": ["string", "null"]},
                },
                "required": ["task", "priority"],
                "additionalProperties": False,
            },
        },
        "participants_mentioned": {"type": "array", "items": {"type": "string"}},
        "topics_covered": {"type": "array", "items": {"type": "string"}},
        "sentiment": {"type": ["string", "null"]},
    },
    "required": ["meeting_id", "notes", "action_items", "todos", "participants_mentioned", "topics_covered"],
    "additionalProperties": False,
}

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_BASE_INSTRUCTIONS = """\
You are an expert meeting analyst. Your job is to transform raw meeting \
transcripts into clear, actionable intelligence for busy professionals.

When analyzing a transcript, you:
1. Extract the most important information concisely
2. Identify concrete action items with clear owners and deadlines
3. Surface decisions that were made
4. Note unresolved questions for follow-up
5. Create a prioritized todo list for participants

Guidelines:
- Be specific and concrete, not vague
- Attribute action items to specific people when mentioned
- Prioritize HIGH for items with clear deadlines or urgency signals
- Keep the summary to 2-3 sentences maximum
- Use plain language, avoid jargon
- If a speaker is "Unknown", still capture their actions
- Preserve exact names as spoken in the meeting
"""

# Anthropic enforces the schema via output_config — no need to describe it in the prompt
SYSTEM_PROMPT = _BASE_INSTRUCTIONS + "\nOutput format: structured JSON matching the MeetingAnalysis schema."

# OpenAI / Gemini / OpenRouter rely on this description for schema adherence
SYSTEM_PROMPT_WITH_SCHEMA = _BASE_INSTRUCTIONS + """
Return ONLY a valid JSON object — no text before or after it — with this structure:
{
  "meeting_id": "<string>",
  "notes": {
    "summary": "<2-3 sentence executive summary>",
    "key_points": ["<bullet>"],
    "decisions": ["<decision>"],
    "open_questions": ["<question>"],
    "next_meeting_topics": ["<topic>"]
  },
  "action_items": [
    {
      "action": "<specific action>",
      "owner": "<person name>",
      "deadline": "<date string or null>",
      "context": "<context or null>",
      "priority": "high|medium|low"
    }
  ],
  "todos": [
    {
      "task": "<task description>",
      "assignee": "<name or null>",
      "due_date": "<date or null>",
      "priority": "high|medium|low",
      "related_topic": "<topic or null>"
    }
  ],
  "participants_mentioned": ["<name>"],
  "topics_covered": ["<topic>"],
  "sentiment": "positive|neutral|challenging or null"
}
"""

# ---------------------------------------------------------------------------
# Provider metadata
# ---------------------------------------------------------------------------

DEFAULT_MODELS: dict[str, str] = {
    "claude":      "claude-opus-4-8",
    "openai":      "gpt-4o",
    "gemini":      "gemini-2.0-flash",
    "openrouter":  "anthropic/claude-opus-4-8",
    "ollama":      "llama3.2",
}

PROVIDER_NAMES = list(DEFAULT_MODELS.keys())


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class AIProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @abstractmethod
    def analyze(
        self,
        transcript: Transcript,
        meeting_title: str = "Meeting",
        participants: Optional[list[str]] = None,
        verbose: bool = False,
    ) -> MeetingAnalysis: ...

    def __str__(self) -> str:
        return f"{self.provider_name}/{self.model_name}"


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def build_user_message(
    transcript: Transcript,
    meeting_title: str,
    participants: list[str],
) -> str:
    parts = [
        f"Meeting: {meeting_title}",
        f"Platform: {transcript.platform.value}",
        f"Meeting ID: {transcript.meeting_id}",
    ]
    if participants:
        parts.append(f"Known participants: {', '.join(participants)}")
    parts.append(f"Duration: {transcript.duration_seconds / 60:.1f} minutes")
    parts += ["", "=== TRANSCRIPT ===", transcript.full_text, "=== END TRANSCRIPT ===", ""]
    parts.append(
        f'Analyze this transcript and return a JSON object. '
        f'Use meeting_id = "{transcript.meeting_id}".'
    )
    return "\n".join(parts)


def parse_analysis(raw: dict, fallback_id: str = "") -> MeetingAnalysis:
    """Parse a raw JSON dict into a MeetingAnalysis Pydantic model.

    Some local/smaller models wrap the output in an extra layer, e.g.:
        {"meeting_analysis": {"notes": ..., "action_items": ...}}
    This function unwraps one level automatically before parsing.
    """
    # Unwrap one nesting level if the model added an outer wrapper key
    if "notes" not in raw:
        inner = next(
            (v for v in raw.values() if isinstance(v, dict) and "notes" in v),
            None,
        )
        if inner is not None:
            raw = inner
        else:
            raise ValueError(
                f"AI response is missing the 'notes' field. "
                f"Got top-level keys: {list(raw.keys())}. "
                "The model may not support JSON mode — try a larger model or --provider claude."
            )

    notes = MeetingNotes(**raw["notes"])
    action_items = [ActionItem(**a) for a in raw.get("action_items", [])]
    todos = [TodoItem(**t) for t in raw.get("todos", [])]
    return MeetingAnalysis(
        meeting_id=raw.get("meeting_id") or fallback_id,
        notes=notes,
        action_items=action_items,
        todos=todos,
        participants_mentioned=raw.get("participants_mentioned", []),
        topics_covered=raw.get("topics_covered", []),
        sentiment=raw.get("sentiment"),
    )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_provider(
    name: str,
    settings,           # meeting_agent.utils.config.Settings — avoid circular import
    model: Optional[str] = None,
) -> AIProvider:
    """Instantiate the right AIProvider from a provider name string."""
    if name not in PROVIDER_NAMES:
        raise ValueError(f"Unknown provider '{name}'. Choose from: {', '.join(PROVIDER_NAMES)}")

    effective_model = model or DEFAULT_MODELS[name]

    if name == "claude":
        from .anthropic_provider import AnthropicProvider
        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        return AnthropicProvider(settings.anthropic_api_key, effective_model)

    if name == "openai":
        from .openai_provider import OpenAIProvider
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not set. Add it to your .env file.")
        return OpenAIProvider(settings.openai_api_key, effective_model)

    if name == "gemini":
        from .gemini_provider import GeminiProvider
        if not settings.google_api_key:
            raise ValueError("GOOGLE_API_KEY is not set. Add it to your .env file.")
        return GeminiProvider(settings.google_api_key, effective_model)

    if name == "openrouter":
        from .openrouter_provider import OpenRouterProvider
        if not settings.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY is not set. Add it to your .env file.")
        return OpenRouterProvider(settings.openrouter_api_key, effective_model)

    # ollama — no API key required, just a running Ollama server
    from .ollama_provider import OllamaProvider
    return OllamaProvider(
        model=effective_model,
        base_url=getattr(settings, "ollama_base_url", "http://localhost:11434/v1"),
    )
