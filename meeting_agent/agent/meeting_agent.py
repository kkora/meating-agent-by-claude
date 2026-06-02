"""Main meeting agent orchestrator.

Ties together platform integrations and the Claude analyzer.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from ..integrations.ms_teams import TeamsClient
from ..integrations.zoom import ZoomClient
from ..models.meeting import Meeting, MeetingPlatform, Transcript
from ..models.output import MeetingAnalysis
from ..utils.config import Settings
from .analyzer import TranscriptAnalyzer


class MeetingAgent:
    """Orchestrates transcript retrieval and Claude analysis."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._analyzer = TranscriptAnalyzer(api_key=settings.anthropic_api_key)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def process_teams_meeting(
        self,
        user_id: str,
        meeting_id: str,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        """Fetch a Teams meeting transcript and analyze it."""
        async with TeamsClient(self._settings) as client:
            if verbose:
                print(f"[Teams] Fetching meeting {meeting_id}...")
            meeting = await client.get_meeting(user_id, meeting_id)
            transcript = await client.get_transcript(user_id, meeting_id)

        if transcript is None:
            raise RuntimeError(
                f"No transcript found for Teams meeting {meeting_id}. "
                "Transcription may not be enabled or the meeting hasn't ended yet."
            )

        return self._run_analysis(meeting, transcript, verbose=verbose)

    async def process_zoom_meeting(
        self,
        meeting_id: str,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        """Fetch a Zoom meeting transcript and analyze it."""
        async with ZoomClient(self._settings) as client:
            if verbose:
                print(f"[Zoom] Fetching meeting {meeting_id}...")
            meeting = await client.get_meeting(meeting_id)
            transcript = await client.get_transcript(meeting_id)

        if transcript is None:
            raise RuntimeError(
                f"No transcript found for Zoom meeting {meeting_id}. "
                "Cloud recording with transcription may not be enabled."
            )

        return self._run_analysis(meeting, transcript, verbose=verbose)

    def process_local_transcript(
        self,
        transcript_path: Union[str, Path],
        meeting_id: str = "local",
        meeting_title: str = "Meeting",
        platform: MeetingPlatform = MeetingPlatform.TEAMS,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        """Analyze a locally stored VTT or plain-text transcript."""
        path = Path(transcript_path)
        raw_text = path.read_text(encoding="utf-8")

        transcript = Transcript(
            meeting_id=meeting_id,
            platform=platform,
            raw_text=raw_text,
        )
        meeting = Meeting(
            id=meeting_id,
            platform=platform,
            title=meeting_title,
        )
        return self._run_analysis(meeting, transcript, verbose=verbose)

    def save_analysis(
        self,
        analysis: MeetingAnalysis,
        output_dir: Optional[Path] = None,
    ) -> Path:
        """Save the analysis to JSON and a human-readable markdown report."""
        out_dir = output_dir or self._settings.output_dir
        out_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{analysis.meeting_id}_{timestamp}"

        # JSON dump
        json_path = out_dir / f"{base_name}.json"
        json_path.write_text(
            analysis.model_dump_json(indent=2), encoding="utf-8"
        )

        # Markdown report
        md_path = out_dir / f"{base_name}.md"
        md_path.write_text(_render_markdown(analysis), encoding="utf-8")

        return md_path

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run_analysis(
        self,
        meeting: Meeting,
        transcript: Transcript,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        if verbose:
            print(
                f"[Analyzer] Sending transcript to Claude "
                f"({len(transcript.full_text):,} chars, "
                f"{transcript.duration_seconds / 60:.1f} min)..."
            )
        analysis = self._analyzer.analyze(
            transcript=transcript,
            meeting_title=meeting.title,
            participants=meeting.participants,
            verbose=verbose,
        )
        return analysis


def _render_markdown(analysis: MeetingAnalysis) -> str:
    lines = [
        f"# Meeting Analysis: {analysis.meeting_id}",
        "",
        "## Summary",
        "",
        analysis.notes.summary,
        "",
    ]

    if analysis.notes.key_points:
        lines += ["## Key Points", ""]
        for point in analysis.notes.key_points:
            lines.append(f"- {point}")
        lines.append("")

    if analysis.notes.decisions:
        lines += ["## Decisions Made", ""]
        for d in analysis.notes.decisions:
            lines.append(f"- {d}")
        lines.append("")

    if analysis.action_items:
        lines += ["## Action Items", ""]
        lines.append("| Action | Owner | Priority | Deadline |")
        lines.append("|--------|-------|----------|----------|")
        for item in sorted(analysis.action_items, key=lambda x: x.priority.value):
            deadline = item.deadline or "—"
            lines.append(
                f"| {item.action} | {item.owner} | {item.priority.value.upper()} | {deadline} |"
            )
        lines.append("")

    if analysis.todos:
        lines += ["## To-Do List", ""]
        for todo in analysis.todos:
            assignee = f" ({todo.assignee})" if todo.assignee else ""
            due = f" — due {todo.due_date}" if todo.due_date else ""
            lines.append(f"- [ ] [{todo.priority.value.upper()}] {todo.task}{assignee}{due}")
        lines.append("")

    if analysis.notes.open_questions:
        lines += ["## Open Questions", ""]
        for q in analysis.notes.open_questions:
            lines.append(f"- {q}")
        lines.append("")

    if analysis.topics_covered:
        lines += [f"**Topics:** {', '.join(analysis.topics_covered)}", ""]

    if analysis.sentiment:
        lines += [f"**Overall Sentiment:** {analysis.sentiment}", ""]

    return "\n".join(lines)
