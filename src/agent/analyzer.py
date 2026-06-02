"""Claude-powered transcript analyzer.

Uses:
- claude-opus-4-8 with adaptive thinking for deep analysis
- Prompt caching on the large system prompt (stable across all calls)
- Structured output via messages.parse() + Pydantic
- Streaming for real-time feedback on long transcripts
"""
from __future__ import annotations

import json
from typing import Optional

import anthropic

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis, MeetingNotes, ActionItem, TodoItem, Priority

# System prompt is stable across all analyses — cache it
SYSTEM_PROMPT = """\
You are an expert meeting analyst. Your job is to transform raw meeting transcripts into \
clear, actionable intelligence for busy professionals.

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

Output format: structured JSON matching the MeetingAnalysis schema.
"""

# JSON schema for structured output — derived from MeetingAnalysis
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
    "required": [
        "meeting_id", "notes", "action_items", "todos",
        "participants_mentioned", "topics_covered",
    ],
    "additionalProperties": False,
}


class TranscriptAnalyzer:
    """Analyzes meeting transcripts using Claude with prompt caching."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        self._client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def analyze(
        self,
        transcript: Transcript,
        meeting_title: str = "Meeting",
        participants: Optional[list[str]] = None,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        """Analyze a transcript and return structured meeting intelligence.

        The system prompt is cached (prefix cache) so repeated analyses
        cost ~90% less on the system prompt tokens.
        """
        user_content = _build_user_message(
            transcript=transcript,
            meeting_title=meeting_title,
            participants=participants or [],
        )

        if verbose:
            print(f"  Sending transcript to Claude ({len(transcript.full_text)} chars)...")

        # Structured output with prompt caching on the system prompt.
        # Combining effort + format in a single output_config dict.
        response = self._client.messages.create(
            model="claude-opus-4-8",
            max_tokens=8192,
            thinking={"type": "adaptive"},
            output_config={
                "effort": "high",
                "format": {
                    "type": "json_schema",
                    "schema": ANALYSIS_SCHEMA,
                },
            },
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    # Cache the stable system prompt — saves ~90% on repeated calls
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_content}],
        )

        # Extract JSON from text block
        text_block = next(
            (b for b in response.content if b.type == "text"), None
        )
        if not text_block:
            raise RuntimeError("Claude returned no text content")

        if verbose:
            cache_read = response.usage.cache_read_input_tokens or 0
            cache_write = response.usage.cache_creation_input_tokens or 0
            print(
                f"  Tokens — input: {response.usage.input_tokens}, "
                f"cache_read: {cache_read}, cache_write: {cache_write}, "
                f"output: {response.usage.output_tokens}"
            )

        raw = json.loads(text_block.text)
        return _parse_analysis(raw)

    def analyze_stream(
        self,
        transcript: Transcript,
        meeting_title: str = "Meeting",
        participants: Optional[list[str]] = None,
    ) -> MeetingAnalysis:
        """Stream the analysis response (better UX for long transcripts)."""
        user_content = _build_user_message(transcript, meeting_title, participants or [])
        collected_text = []

        with self._client.messages.stream(
            model="claude-opus-4-8",
            max_tokens=8192,
            thinking={"type": "adaptive"},
            output_config={
                "format": {"type": "json_schema", "schema": ANALYSIS_SCHEMA},
                "effort": "high",
            },
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_content}],
        ) as stream:
            for event in stream:
                if (
                    event.type == "content_block_delta"
                    and event.delta.type == "text_delta"
                ):
                    collected_text.append(event.delta.text)

        raw = json.loads("".join(collected_text))
        return _parse_analysis(raw)


def _build_user_message(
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
    parts.append("")
    parts.append("=== TRANSCRIPT ===")
    parts.append(transcript.full_text)
    parts.append("=== END TRANSCRIPT ===")
    parts.append("")
    parts.append(
        f'Analyze this transcript and return a JSON object matching the schema. '
        f'Use meeting_id = "{transcript.meeting_id}".'
    )
    return "\n".join(parts)


def _parse_analysis(raw: dict) -> MeetingAnalysis:
    """Parse raw JSON dict into a MeetingAnalysis model."""
    notes = MeetingNotes(**raw["notes"])
    action_items = [ActionItem(**a) for a in raw.get("action_items", [])]
    todos = [TodoItem(**t) for t in raw.get("todos", [])]
    return MeetingAnalysis(
        meeting_id=raw["meeting_id"],
        notes=notes,
        action_items=action_items,
        todos=todos,
        participants_mentioned=raw.get("participants_mentioned", []),
        topics_covered=raw.get("topics_covered", []),
        sentiment=raw.get("sentiment"),
    )
