"""Calls comms_and_voice's /internal routes as the Screening service: the same short-lived service
tokens as for Recruitment (app/clients/recruitment.py), but with aud "comms_and_voice", so a token
for one service can't be replayed at the other. comms_and_voice checks it with our public key.

Over the Docker network (http://comms-and-voice:8000), never through the gateway.
"""

from typing import Any

from app.clients.recruitment import RecruitmentClient
from app.core.config import settings


class CommsClient(RecruitmentClient):
    peer = "comms_and_voice"

    @property
    def audience(self) -> str:
        return settings.COMMS_AUDIENCE

    @classmethod
    def from_settings(cls) -> "CommsClient":
        return cls(settings.COMMS_INTERNAL_URL, settings.COMMS_TIMEOUT_SECONDS)

    def transcript(self, invitation_id: int) -> dict[str, Any]:
        """Every call of the invitation, oldest first, each with its turns (speaker, text)."""
        return self._get(f"/internal/v1/invitations/{invitation_id}/transcript")["data"]
