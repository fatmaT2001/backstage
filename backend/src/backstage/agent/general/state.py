from typing import NotRequired

from langchain.agents import AgentState


class GeneralState(AgentState):
    name: NotRequired[str]
    memory: NotRequired[str]
    summary: NotRequired[str]
