"""Gemini Live voices for partners. A partner sounds the same in every session."""

import logging

from backstage.data.models import TrainingAgent
from backstage.llms import single_call_model

logger = logging.getLogger(__name__)

WOMEN = ("Kore", "Aoede", "Sulafat", "Gacrux", "Leda", "Vindemiatrix")
MEN = ("Charon", "Orus", "Algenib", "Achird", "Puck", "Sadaltager")


async def pick_voice(agent: TrainingAgent) -> str:
    """A woman's or a man's voice, judged from the partner's name, role and persona. The
    partner's id picks which one, so it stays the same. A man's voice when no model answers."""
    try:
        response = await single_call_model().ainvoke(
            "Is this character a man or a woman? Judge from the name, role and persona. "
            "Reply with one word: man or woman.\n\n"
            f"Name: {agent.name}\nRole: {agent.role}\nPersona: {agent.persona}"
        )
        answer = response.text.strip().lower()
    except Exception:
        logger.exception("[voice] could not pick a voice")
        answer = ""
    voices = WOMEN if "woman" in answer else MEN
    return voices[agent.id.int % len(voices)]
