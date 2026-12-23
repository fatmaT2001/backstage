from enum import StrEnum

from sqlalchemy import Enum
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def choice_values(choices: type[StrEnum]) -> list[str]:
    return [choice.value for choice in choices]


def text_choice(choices: type[StrEnum]) -> Enum:
    """A text column holding one of `choices`. The migrations keep the matching check."""
    return Enum(
        choices,
        native_enum=False,
        create_constraint=False,
        values_callable=choice_values,
    )
