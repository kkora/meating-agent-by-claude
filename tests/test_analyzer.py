"""Tests for the transcript analyzer and provider layer.

Run with: pytest tests/ -v
Integration tests (hit real APIs) are skipped unless the matching API key env var is set.
"""
from __future__ import annotations

import os
import pytest

from meeting_agent.models.meeting import MeetingPlatform, Transcript, TranscriptSegment
from meeting_agent.models.output import MeetingAnalysis, Priority
from meeting_agent.integrations.ms_teams import _parse_vtt, _extract_speaker
from meeting_agent.integrations.zoom import _parse_zoom_vtt
from meeting_agent.providers.base import (
    build_user_message,
    parse_analysis,
    DEFAULT_MODELS,
    PROVIDER_NAMES,
    create_provider,
)

# ---------------------------------------------------------------------------
# Unit tests — no API calls
# ---------------------------------------------------------------------------

SAMPLE_VTT = """\
WEBVTT

00:00:01.000 --> 00:00:05.000
<v Alice>Let's discuss the Q4 roadmap.

00:00:06.000 --> 00:00:10.000
<v Bob>I think we should prioritize the mobile app launch.

00:00:11.000 --> 00:00:15.000
<v Alice>Agreed. Bob, can you take ownership of the launch plan by Friday?
"""


def test_parse_vtt_segments():
    segments = _parse_vtt(SAMPLE_VTT)
    assert len(segments) == 3
    assert segments[0].speaker == "Alice"
    assert "Q4 roadmap" in segments[0].text
    assert segments[1].speaker == "Bob"
    assert segments[0].start_time == pytest.approx(1.0)
    assert segments[0].end_time == pytest.approx(5.0)


def test_extract_speaker_with_tag():
    speaker, text = _extract_speaker("<v John Smith>Hello there")
    assert speaker == "John Smith"
    assert text == "Hello there"


def test_extract_speaker_without_tag():
    speaker, text = _extract_speaker("Just some text")
    assert speaker == "Unknown"
    assert text == "Just some text"


def test_transcript_full_text():
    transcript = Transcript(
        meeting_id="test-123",
        platform=MeetingPlatform.TEAMS,
        segments=[
            TranscriptSegment(speaker="Alice", text="Hello", start_time=0, end_time=2),
            TranscriptSegment(speaker="Bob", text="Hi there", start_time=3, end_time=5),
        ],
    )
    text = transcript.full_text
    assert "[Alice] Hello" in text
    assert "[Bob] Hi there" in text


def test_transcript_duration():
    transcript = Transcript(
        meeting_id="test",
        platform=MeetingPlatform.ZOOM,
        segments=[
            TranscriptSegment(speaker="A", text="x", start_time=0, end_time=3600),
        ],
    )
    assert transcript.duration_seconds == 3600.0


def test_zoom_vtt_parsing():
    zoom_vtt = """\
WEBVTT

00:00:01.000 --> 00:00:04.000
Alice Smith: Let's start the meeting.

00:00:05.000 --> 00:00:08.000
Bob Jones: Sounds good.
"""
    segments = _parse_zoom_vtt(zoom_vtt)
    assert len(segments) >= 1


def test_provider_names_and_defaults():
    assert set(PROVIDER_NAMES) == {"claude", "openai", "gemini", "openrouter", "ollama"}
    assert all(v for v in DEFAULT_MODELS.values())


def test_build_user_message():
    transcript = Transcript(
        meeting_id="m1",
        platform=MeetingPlatform.TEAMS,
        raw_text="Alice: Hi\nBob: Hello",
    )
    msg = build_user_message(transcript, "Standup", ["Alice", "Bob"])
    assert "m1" in msg
    assert "Standup" in msg
    assert "Alice: Hi" in msg


def test_parse_analysis_roundtrip():
    raw = {
        "meeting_id": "test-01",
        "notes": {
            "summary": "Short meeting.",
            "key_points": ["Point A"],
            "decisions": ["Go with plan B"],
            "open_questions": ["When?"],
            "next_meeting_topics": [],
        },
        "action_items": [
            {"action": "Write report", "owner": "Alice", "priority": "high",
             "deadline": "Friday", "context": None}
        ],
        "todos": [
            {"task": "Review doc", "assignee": "Bob", "due_date": None,
             "priority": "medium", "related_topic": None}
        ],
        "participants_mentioned": ["Alice", "Bob"],
        "topics_covered": ["Q4"],
        "sentiment": "positive",
    }
    analysis = parse_analysis(raw)
    assert analysis.meeting_id == "test-01"
    assert analysis.notes.summary == "Short meeting."
    assert analysis.action_items[0].owner == "Alice"
    assert analysis.todos[0].task == "Review doc"


def test_create_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown provider"):
        create_provider("unknown_ai", object())


# ---------------------------------------------------------------------------
# Integration tests — skipped unless API key is present
# ---------------------------------------------------------------------------

SAMPLE_TRANSCRIPT = """\
[Alice] Good morning everyone. Let's start today's sprint review.
[Bob] Thanks Alice. I finished the authentication module — it's ready for review.
[Carol] I checked it yesterday. There are edge cases around session expiry. \
Bob, can you address those by Thursday?
[Bob] Sure, I'll get that done by Thursday.
[Alice] Great. Carol, what's the status on the API documentation?
[Carol] About 70% done. I need another week.
[Alice] Let's aim to finish it by next Friday. Any blockers?
[Carol] I need the final API spec from David. He said it wasn't ready yet.
[Alice] David, can you send Carol the final spec by Wednesday?
[David] Yes, I'll send it tomorrow actually.
[Alice] Perfect. Any other items?
[Bob] We should schedule a security review before launch.
[Alice] Good point — I'll set one up for next week.
"""


def _make_transcript(meeting_id: str = "sprint-01") -> Transcript:
    return Transcript(
        meeting_id=meeting_id,
        platform=MeetingPlatform.TEAMS,
        raw_text=SAMPLE_TRANSCRIPT,
    )


def _assert_valid_analysis(analysis: MeetingAnalysis, meeting_id: str) -> None:
    assert isinstance(analysis, MeetingAnalysis)
    assert analysis.meeting_id == meeting_id
    assert analysis.notes.summary
    assert len(analysis.notes.key_points) > 0
    assert len(analysis.action_items) > 0
    owners = [a.owner for a in analysis.action_items]
    assert any("Bob" in o for o in owners), f"Expected Bob in owners: {owners}"
    for item in analysis.action_items:
        assert item.priority in Priority


@pytest.mark.skipif(not os.getenv("ANTHROPIC_API_KEY"), reason="ANTHROPIC_API_KEY not set")
def test_claude_integration():
    from meeting_agent.agent.analyzer import TranscriptAnalyzer
    analyzer = TranscriptAnalyzer(provider="claude")
    analysis = analyzer.analyze(
        _make_transcript("sprint-claude"),
        meeting_title="Sprint Review",
        participants=["Alice", "Bob", "Carol", "David"],
        verbose=True,
    )
    _assert_valid_analysis(analysis, "sprint-claude")


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_openai_integration():
    from meeting_agent.agent.analyzer import TranscriptAnalyzer
    analyzer = TranscriptAnalyzer(provider="openai", model="gpt-4o")
    analysis = analyzer.analyze(
        _make_transcript("sprint-openai"),
        meeting_title="Sprint Review",
        verbose=True,
    )
    _assert_valid_analysis(analysis, "sprint-openai")


@pytest.mark.skipif(not os.getenv("GOOGLE_API_KEY"), reason="GOOGLE_API_KEY not set")
def test_gemini_integration():
    from meeting_agent.agent.analyzer import TranscriptAnalyzer
    analyzer = TranscriptAnalyzer(provider="gemini", model="gemini-1.5-flash")
    analysis = analyzer.analyze(
        _make_transcript("sprint-gemini"),
        meeting_title="Sprint Review",
        verbose=True,
    )
    _assert_valid_analysis(analysis, "sprint-gemini")


@pytest.mark.skipif(not os.getenv("OPENROUTER_API_KEY"), reason="OPENROUTER_API_KEY not set")
def test_openrouter_integration():
    from meeting_agent.agent.analyzer import TranscriptAnalyzer
    analyzer = TranscriptAnalyzer(provider="openrouter", model="openai/gpt-4o-mini")
    analysis = analyzer.analyze(
        _make_transcript("sprint-openrouter"),
        meeting_title="Sprint Review",
        verbose=True,
    )
    _assert_valid_analysis(analysis, "sprint-openrouter")


def _ollama_running() -> bool:
    """Return True if a local Ollama server is reachable."""
    import urllib.request
    try:
        urllib.request.urlopen("http://localhost:11434", timeout=2)
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _ollama_running(), reason="Ollama not running locally")
def test_ollama_integration():
    """Requires: ollama serve  +  ollama pull llama3.2 (or qwen2.5:7b)."""
    from meeting_agent.agent.analyzer import TranscriptAnalyzer
    analyzer = TranscriptAnalyzer(provider="ollama", model="llama3.2")
    analysis = analyzer.analyze(
        _make_transcript("sprint-ollama"),
        meeting_title="Sprint Review",
        verbose=True,
    )
    _assert_valid_analysis(analysis, "sprint-ollama")


def test_ollama_provider_defaults():
    """OllamaProvider should be constructable without any API key."""
    from meeting_agent.providers.ollama_provider import OllamaProvider
    p = OllamaProvider(model="qwen2.5:7b")
    assert p.provider_name == "ollama"
    assert p.model_name == "qwen2.5:7b"
    assert str(p) == "ollama/qwen2.5:7b"
