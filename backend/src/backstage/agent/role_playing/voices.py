"""Gemini Live voices for partners. Each look has its own voice, the way it has its own face."""

from backstage.data.models import Avatar, TrainingAgent

VOICES = {
    Avatar.MONA: "Kore",
    Avatar.LAYLA: "Sulafat",
    Avatar.NOUR: "Leda",
    Avatar.HUDA: "Gacrux",
    Avatar.TAREK: "Orus",
    Avatar.YOUSEF: "Puck",
    Avatar.OMAR: "Algenib",
    Avatar.ADAM: "Achird",
}


def look_of(agent: TrainingAgent) -> Avatar:
    """The partner's look. A partner made before looks existed gets the one the app shows for its
    name: the same sum and order as AgentAvatar in the frontend, so keep the two in step."""
    if agent.avatar:
        return Avatar(agent.avatar)
    looks = list(Avatar)
    return looks[sum(ord(character) for character in agent.name) % len(looks)]


def pick_voice(agent: TrainingAgent) -> str:
    return VOICES[look_of(agent)]
