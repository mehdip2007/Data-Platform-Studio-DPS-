"""The base class every Canonical Project Model type derives from.

Centralising the model configuration means the model's guarantees - immutability, no silent
acceptance of unknown fields - are properties of the *model layer* rather than something each
class has to remember to opt into. See ADR-0003.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator

from dps.core.model.primitives import check_text

__all__ = ["DpsModel"]


class DpsModel(BaseModel):
    """Frozen, strict base model.

    Configuration choices and why they are made:

    ``frozen=True``
        The project model is a value, not a mutable object graph. Every change produces a new
        model, which is what makes undo, diffing and "the AI edits the model, not the files"
        tractable. Collection fields are declared as ``tuple`` or ``ImmutableMapping`` so that
        immutability holds all the way down, not just at the attribute level.

    ``extra="forbid"``
        A typo in a project file must fail loudly. Silently dropping an unrecognised key would
        mean the generated platform quietly differs from what the user wrote.

    ``validate_assignment=True``
        Belt and braces: assignment is already blocked by ``frozen``, but this ensures any future
        relaxation still validates.

    ``str_strip_whitespace=True``
        Hand-edited YAML routinely carries trailing spaces; they must not become part of an
        identifier.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True,
        validate_default=True,
    )

    @field_validator("*", mode="after")
    @classmethod
    def _reject_unrepresentable_text(cls, value: object) -> object:
        """Reject strings a project file cannot carry unchanged.

        Applied to every field of every model rather than field by field, because the failure it
        prevents - a model that saves but reloads differently - is silent, and a per-field opt-in
        is a rule someone will eventually forget. Non-string fields pass straight through; the
        open-ended ``settings`` mapping is checked separately by
        :func:`~dps.core.model.primitives.freeze`.
        """
        if isinstance(value, str):
            check_text(value)
        return value
