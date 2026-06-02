"""Zoom integration via Zoom API v2.

Requires a Server-to-Server OAuth App with these scopes:
  - meeting:read:admin
  - recording:read:admin
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta
from typing import Optional

import httpx

from ..models.meeting import Meeting, MeetingPlatform, Transcript, TranscriptSegment
from ..utils.config import Settings


ZOOM_API = "https://api.zoom.us/v2"
ZOOM_TOKEN_URL = "https://zoom.us/oauth/token"


class ZoomClient:
    """Async client for Zoom API v2 (Server-to-Server OAuth)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.zoom_configured:
            raise ValueError(
                "Zoom not configured. Set ZOOM_ACCOUNT_ID, ZOOM_CLIENT_ID, "
                "ZOOM_CLIENT_SECRET in your .env file."
            )
        self._settings = settings
        self._token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None
        self._http = httpx.AsyncClient(timeout=30.0)

    async def _get_token(self) -> str:
        if self._token and self._token_expiry and datetime.utcnow() < self._token_expiry:
            return self._token

        credentials = base64.b64encode(
            f"{self._settings.zoom_client_id}:{self._settings.zoom_client_secret}".encode()
        ).decode()

        resp = await self._http.post(
            ZOOM_TOKEN_URL,
            params={
                "grant_type": "account_credentials",
                "account_id": self._settings.zoom_account_id,
            },
            headers={"Authorization": f"Basic {credentials}"},
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        self._token_expiry = datetime.utcnow() + timedelta(seconds=data["expires_in"] - 60)
        return self._token

    async def _get(self, path: str, params: Optional[dict] = None) -> dict:
        token = await self._get_token()
        resp = await self._http.get(
            f"{ZOOM_API}{path}",
            params=params,
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return resp.json()

    async def get_meeting(self, meeting_id: str) -> Meeting:
        """Fetch meeting metadata."""
        data = await self._get(f"/meetings/{meeting_id}")
        return Meeting(
            id=str(meeting_id),
            platform=MeetingPlatform.ZOOM,
            title=data.get("topic", "Zoom Meeting"),
            organizer=data.get("host_email"),
            start_time=datetime.fromisoformat(data["start_time"].rstrip("Z"))
            if data.get("start_time")
            else None,
        )

    async def get_transcript(self, meeting_id: str) -> Optional[Transcript]:
        """Fetch transcript from cloud recording."""
        try:
            data = await self._get(f"/meetings/{meeting_id}/recordings")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

        recording_files = data.get("recording_files", [])
        # Find the transcript file
        transcript_file = next(
            (
                f
                for f in recording_files
                if f.get("file_type") == "TRANSCRIPT"
                and f.get("status") == "completed"
            ),
            None,
        )
        if not transcript_file:
            # Fall back to VTT file
            transcript_file = next(
                (f for f in recording_files if f.get("file_extension") == "VTT"),
                None,
            )
        if not transcript_file:
            return None

        download_url = transcript_file.get("download_url")
        token = await self._get_token()
        resp = await self._http.get(
            download_url,
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=True,
        )
        resp.raise_for_status()

        # Zoom transcripts are in VTT format
        segments = _parse_zoom_vtt(resp.text)
        return Transcript(
            meeting_id=str(meeting_id),
            platform=MeetingPlatform.ZOOM,
            segments=segments,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "ZoomClient":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()


def _parse_zoom_vtt(vtt_text: str) -> list[TranscriptSegment]:
    """Parse Zoom VTT transcript (speaker lines preceded by name)."""
    segments: list[TranscriptSegment] = []
    lines = vtt_text.strip().splitlines()
    i = 0
    current_speaker = "Unknown"

    while i < len(lines):
        line = lines[i].strip()

        # Timestamp line
        if "-->" in line:
            times = line.split("-->")
            start = _vtt_time(times[0].strip())
            end = _vtt_time(times[1].strip().split()[0])

            # Next lines are speaker/text
            i += 1
            text_parts = []
            while i < len(lines) and lines[i].strip():
                part = lines[i].strip()
                # Zoom format: "Speaker Name: text" or just "text"
                if ":" in part and len(part.split(":")[0]) < 40:
                    possible_speaker, rest = part.split(":", 1)
                    # Heuristic: speaker names are short and capitalised
                    if possible_speaker.istitle() or possible_speaker.isupper():
                        current_speaker = possible_speaker.strip()
                        text_parts.append(rest.strip())
                    else:
                        text_parts.append(part)
                else:
                    text_parts.append(part)
                i += 1

            if text_parts:
                segments.append(
                    TranscriptSegment(
                        speaker=current_speaker,
                        text=" ".join(text_parts),
                        start_time=start,
                        end_time=end,
                    )
                )
            continue

        i += 1

    return segments


def _vtt_time(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    m, s = parts
    return int(m) * 60 + float(s)
