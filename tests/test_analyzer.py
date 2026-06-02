"""Tests for the transcript analyzer.

Run with: pytest tests/ -v
Integration test (hits Claude API) is skipped unless ANTHROPIC_API_KEY is set.
"""
from __future__ import annotations

import os
import pytest

from meeting_agent.models.meeting import MeetingPlatform, Transcript, TranscriptSegment
from meeting_agent.models.output import MeetingAnalysis, Priority
from meeting_agent.integrations.ms_teams import _parse_vtt, _extract_speaker
from meeting_agent.integrations.zoom import _parse_zoom_vtt


# ---------------------------------------------------------------------------
# Unit tests (no API calls)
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


# ---------------------------------------------------------------------------
# Integration test (requires ANTHROPIC_API_KEY)
# ---------------------------------------------------------------------------


SAMPLE_TRANSCRIPT_TEXT = """\
[Alice] Good morning everyone. Let's get started with today's sprint review.
[Bob] Thanks Alice. I finished the authentication module and it's ready for review.
[Carol] I had a look at it yesterday. There are a few edge cases we need to handle \
around session expiry. Bob, can you address those by Thursday?
[Bob] Sure, I'll get that done by Thursday.
[Alice] Great. Carol, what's the status on the API documentation?
[Carol] It's about 70% done. I need another week to complete it.
[Alice] Let's aim to have it done by next Friday then. Any blockers?
[Carol] I need the final API spec from David. He mentioned it wasn't ready yet.
[Alice] David, can you send Carol the final spec by Wednesday?
[David] Yes, I'll send it over tomorrow actually.
[Alice] Perfect. Any other items before we close?
[Bob] We should schedule a security review before the launch. That's still an open item.
[Alice] Good point. I'll set up a security review meeting for next week.
"""


@pytest.mark.skipif(
    not os.getenv("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set — skipping integration test",
)
def test_analyze_transcript_integration():
    """Integration test: verifies Claude returns a valid MeetingAnalysis."""
    from meeting_agent.agent.analyzer import TranscriptAnalyzer

    transcript = Transcript(
        meeting_id="sprint-review-001",
        platform=MeetingPlatform.TEAMS,
        raw_text=SAMPLE_TRANSCRIPT_TEXT,
    )

    analyzer = TranscriptAnalyzer()
    analysis = analyzer.analyze(
        transcript=transcript,
        meeting_title="Sprint Review",
        participants=["Alice", "Bob", "Carol", "David"],
        verbose=True,
    )

    assert isinstance(analysis, MeetingAnalysis)
    assert analysis.meeting_id == "sprint-review-001"
    assert analysis.notes.summary
    assert len(analysis.notes.key_points) > 0
    assert len(analysis.action_items) > 0

    # Bob's task about session expiry should be captured
    owners = [a.owner for a in analysis.action_items]
    assert any("Bob" in o for o in owners), f"Expected Bob in action owners, got: {owners}"

    # David's task to send the spec
    assert any("David" in o for o in owners), f"Expected David in action owners, got: {owners}"

    # Priorities should be valid enum values
    for item in analysis.action_items:
        assert item.priority in Priority
