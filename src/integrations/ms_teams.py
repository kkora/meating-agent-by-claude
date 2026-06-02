"""Microsoft Teams integration via Microsoft Graph API.

Requires an Azure App Registration with these permissions:
  - OnlineMeetings.Read (or .ReadWrite)
  - OnlineMeetingTranscript.Read.All
  - User.Read
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

import httpx

from ..models.meeting import Meeting, MeetingPlatform, Transcript, TranscriptSegment
from ..utils.config import Settings


GRAPH_BASE = "https://graph.microsoft.com/v1.0"
TOKEN_URL = "https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"


class TeamsClient:
    """Async client for MS Teams / Microsoft Graph API."""

    def __init__(self, settings: Settings) -> None:
        if not settings.teams_configured:
            raise ValueError(
                "MS Teams not configured. Set AZURE_TENANT_ID, AZURE_CLIENT_ID, "
                "AZURE_CLIENT_SECRET in your .env file."
            )
        self._settings = settings
        self._token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None
        self._http = httpx.AsyncClient(timeout=30.0)

    async def _get_token(self) -> str:
        """Fetch or return cached client-credentials token."""
        if self._token and self._token_expiry and datetime.utcnow() < self._token_expiry:
            return self._token

        url = TOKEN_URL.format(tenant_id=self._settings.azure_tenant_id)
        resp = await self._http.post(
            url,
            data={
                "grant_type": "client_credentials",
                "client_id": self._settings.azure_client_id,
                "client_secret": self._settings.azure_client_secret,
                "scope": "https://graph.microsoft.com/.default",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        # Expire 60 s early to be safe
        from datetime import timedelta
        self._token_expiry = datetime.utcnow() + timedelta(seconds=data["expires_in"] - 60)
        return self._token

    async def _get(self, path: str) -> dict:
        token = await self._get_token()
        resp = await self._http.get(
            f"{GRAPH_BASE}{path}",
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return resp.json()

    async def get_meeting(self, user_id: str, meeting_id: str) -> Meeting:
        """Fetch meeting metadata."""
        data = await self._get(f"/users/{user_id}/onlineMeetings/{meeting_id}")
        participants = [
            p.get("identity", {}).get("user", {}).get("displayName", "Unknown")
            for p in data.get("participants", {}).get("attendees", [])
        ]
        return Meeting(
            id=meeting_id,
            platform=MeetingPlatform.TEAMS,
            title=data.get("subject", "Teams Meeting"),
            organizer=data.get("participants", {})
            .get("organizer", {})
            .get("identity", {})
            .get("user", {})
            .get("displayName"),
            participants=participants,
            start_time=datetime.fromisoformat(data["startDateTime"].rstrip("Z"))
            if data.get("startDateTime")
            else None,
            end_time=datetime.fromisoformat(data["endDateTime"].rstrip("Z"))
            if data.get("endDateTime")
            else None,
        )

    async def get_transcript(self, user_id: str, meeting_id: str) -> Optional[Transcript]:
        """Fetch the first available transcript for a meeting."""
        try:
            data = await self._get(
                f"/users/{user_id}/onlineMeetings/{meeting_id}/transcripts"
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

        transcripts = data.get("value", [])
        if not transcripts:
            return None

        # Fetch the VTT content of the first transcript
        transcript_id = transcripts[0]["id"]
        token = await self._get_token()
        resp = await self._http.get(
            f"{GRAPH_BASE}/users/{user_id}/onlineMeetings/{meeting_id}"
            f"/transcripts/{transcript_id}/content?$format=text/vtt",
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()

        segments = _parse_vtt(resp.text)
        return Transcript(
            meeting_id=meeting_id,
            platform=MeetingPlatform.TEAMS,
            segments=segments,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "TeamsClient":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()


def _parse_vtt(vtt_text: str) -> list[TranscriptSegment]:
    """Parse WebVTT transcript into segments."""
    segments: list[TranscriptSegment] = []
    lines = vtt_text.strip().splitlines()
    i = 0
    while i < len(lines):
        # Look for timestamp lines: 00:00:00.000 --> 00:00:05.000
        if "-->" in lines[i]:
            times = lines[i].split("-->")
            start = _vtt_time(times[0].strip())
            end = _vtt_time(times[1].strip().split()[0])
            text_lines = []
            i += 1
            while i < len(lines) and lines[i].strip():
                text_lines.append(lines[i].strip())
                i += 1
            if text_lines:
                # Speaker is often "<v Speaker Name>text" in VTT
                raw = " ".join(text_lines)
                speaker, text = _extract_speaker(raw)
                segments.append(
                    TranscriptSegment(
                        speaker=speaker,
                        text=text,
                        start_time=start,
                        end_time=end,
                    )
                )
        i += 1
    return segments


def _vtt_time(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    m, s = parts
    return int(m) * 60 + float(s)


def _extract_speaker(text: str) -> tuple[str, str]:
    """Extract <v Speaker>text from VTT cue text."""
    if text.startswith("<v ") and ">" in text:
        end = text.index(">")
        speaker = text[3:end]
        content = text[end + 1:].strip()
        return speaker, content
    return "Unknown", text
