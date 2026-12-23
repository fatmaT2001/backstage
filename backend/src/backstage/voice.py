"""API-side room access. Does not import the LiveKit worker extras."""

from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from livekit import api
from pydantic import BaseModel, ConfigDict

from backstage.config import settings

AGENT_NAME = "backstage"
AgentType = Literal["general", "role_playing"]


class VoiceJob(BaseModel):
    """Server-assigned routing information shared by token generation and the worker."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    agent_type: AgentType
    user_id: UUID
    conversation_id: UUID


def create_voice_token(
    user_id: UUID, conversation_id: UUID, *, agent_type: AgentType = "general"
) -> dict[str, str]:
    """The authenticated route checks ownership and selects the voice flow."""
    room = f"backstage-{conversation_id}-{uuid4().hex}"
    metadata = VoiceJob(
        agent_type=agent_type, user_id=user_id, conversation_id=conversation_id
    ).model_dump_json()
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(f"user-{user_id}")
        .with_ttl(timedelta(minutes=5))
        .with_grants(
            api.VideoGrants(room_join=True, room=room, can_publish_data=agent_type == "general")
        )
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=metadata)]
            )
        )
        .to_jwt()
    )
    return {"url": settings.livekit_url, "token": token}
