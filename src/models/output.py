from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class Priority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ActionItem(BaseModel):
    action: str = Field(description="Specific action to be taken")
    owner: str = Field(description="Person responsible for the action")
    deadline: Optional[str] = Field(
        default=None,
        description="Due date or timeframe (e.g. 'by Friday', '2024-12-01')",
    )
    context: Optional[str] = Field(
        default=None, description="Background context from the meeting"
    )
    priority: Priority = Field(default=Priority.MEDIUM)


class TodoItem(BaseModel):
    task: str = Field(description="Task description")
    assignee: Optional[str] = Field(
        default=None, description="Person assigned to this task"
    )
    due_date: Optional[str] = Field(default=None)
    priority: Priority = Field(default=Priority.MEDIUM)
    related_topic: Optional[str] = Field(
        default=None, description="Meeting topic this task relates to"
    )


class MeetingNotes(BaseModel):
    summary: str = Field(description="2-3 sentence executive summary of the meeting")
    key_points: list[str] = Field(
        description="Bullet points of the most important discussion points"
    )
    decisions: list[str] = Field(
        description="Decisions that were made during the meeting"
    )
    open_questions: list[str] = Field(
        description="Questions that were raised but not resolved"
    )
    next_meeting_topics: list[str] = Field(
        default_factory=list,
        description="Topics suggested for follow-up meetings",
    )


class MeetingAnalysis(BaseModel):
    meeting_id: str
    notes: MeetingNotes
    action_items: list[ActionItem] = Field(default_factory=list)
    todos: list[TodoItem] = Field(default_factory=list)
    participants_mentioned: list[str] = Field(
        default_factory=list,
        description="All people mentioned in the transcript",
    )
    topics_covered: list[str] = Field(
        default_factory=list,
        description="Main topics discussed",
    )
    sentiment: Optional[str] = Field(
        default=None,
        description="Overall meeting sentiment: positive, neutral, or challenging",
    )
