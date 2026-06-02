from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class MeetingPlatform(str, Enum):
    TEAMS = "teams"
    ZOOM = "zoom"


class TranscriptSegment(BaseModel):
    speaker: str
    text: str
    start_time: float  # seconds from meeting start
    end_time: float
    confidence: float = 1.0


class Transcript(BaseModel):
    meeting_id: str
    platform: MeetingPlatform
    segments: list[TranscriptSegment] = Field(default_factory=list)
    raw_text: Optional[str] = None

    @property
    def full_text(self) -> str:
        if self.raw_text:
            return self.raw_text
        return "\n".join(
            f"[{s.speaker}] {s.text}" for s in self.segments
        )

    @property
    def duration_seconds(self) -> float:
        if not self.segments:
            return 0.0
        return self.segments[-1].end_time


class Meeting(BaseModel):
    id: str
    platform: MeetingPlatform
    title: str
    organizer: Optional[str] = None
    participants: list[str] = Field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    transcript: Optional[Transcript] = None
    recording_url: Optional[str] = None
