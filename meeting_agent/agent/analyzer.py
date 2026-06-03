"""Transcript analyzer — thin coordinator that delegates to the selected AI provider."""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

from ..models.meeting import Transcript
from ..models.output import MeetingAnalysis
from ..providers.base import AIProvider, create_provider

if TYPE_CHECKING:
    from ..utils.config import Settings


class TranscriptAnalyzer:
    """Selects an AI provider and runs transcript analysis through it."""

    def __init__(
        self,
        provider: str = "claude",
        model: Optional[str] = None,
        settings: Optional["Settings"] = None,
    ) -> None:
        if settings is None:
            from ..utils.config import get_settings
            settings = get_settings()
        self._provider: AIProvider = create_provider(provider, settings, model)

    @property
    def provider_info(self) -> str:
        return str(self._provider)  # "claude/claude-opus-4-8"

    def analyze(
        self,
        transcript: Transcript,
        meeting_title: str = "Meeting",
        participants: Optional[list[str]] = None,
        verbose: bool = False,
    ) -> MeetingAnalysis:
        return self._provider.analyze(transcript, meeting_title, participants, verbose)
