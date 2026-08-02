"""Primitive value types shared by every model in the Canonical Project Model.

Two things live here and nowhere else:

* **Identifier types.** Slugs are the identity scheme of the whole model (ADR-0003). Keeping
  their pattern in one place means the rules for what a valid id looks like cannot drift.
* **Deep immutability.** Pydantic's ``frozen=True`` prevents attribute assignment but does not
  freeze the containers held in those attributes: a ``dict`` field on a frozen model is still
  mutable in place. :class:`ImmutableMapping` closes that hole for the one place the model has
  to accept open-ended data - a component's plugin-owned settings.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Annotated, Any, Self, TypeVar

from pydantic import GetCoreSchemaHandler, GetJsonSchemaHandler, StringConstraints
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

__all__ = [
    "SECRET_KEY_PATTERN",
    "SLUG_PATTERN",
    "UNREPRESENTABLE_TEXT",
    "ComponentId",
    "ImmutableMapping",
    "JsonData",
    "JsonValue",
    "SecretKey",
    "SettingsMapping",
    "Slug",
    "VersionSpec",
    "check_text",
    "freeze",
    "freeze_mapping",
    "thaw",
]

#: Slugs are lowercase, hyphen-separated, and start with a letter. They are chosen to be
#: simultaneously valid as a DNS label, a Docker Compose service name, a Kubernetes object
#: name and a YAML key, so that a component id can be used verbatim in generated artifacts.
SLUG_PATTERN = r"^[a-z][a-z0-9-]{0,62}$"

#: Secret *keys* follow environment-variable conventions instead, because that is what they
#: are rendered into by the artifact generator.
SECRET_KEY_PATTERN = r"^[A-Z][A-Z0-9_]{0,62}$"

Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
"""A lowercase, hyphen-separated name that is safe to use verbatim in generated artifacts."""

ComponentId = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
"""The primary key of a component within a project. See ADR-0003."""

SecretKey = Annotated[str, StringConstraints(pattern=SECRET_KEY_PATTERN)]
"""The environment-variable-style name a secret is exposed under."""

VersionSpec = Annotated[str, StringConstraints(min_length=1, max_length=64, strip_whitespace=True)]
"""A free-form version specifier such as ``16``, ``3.5.1`` or ``^2.0``.

The core deliberately does not parse this. Version *semantics* differ per technology - Postgres
major-only versioning and Kafka's ``x.y.z`` are not the same language - so interpreting the string
is the owning plugin's job, not the core's.
"""

type JsonValue = (
    str | int | float | bool | tuple[JsonValue, ...] | ImmutableMapping[str, JsonValue] | None
)
"""The immutable counterpart of a JSON value: lists become tuples, objects become mappings."""

type JsonData = str | int | float | bool | Sequence[JsonData] | Mapping[str, JsonData] | None
"""JSON-shaped data as a *caller* supplies it, before freezing.

Deliberately wider than :data:`JsonValue`: it admits plain ``list`` and ``dict`` as well as the
frozen ``tuple`` and :class:`ImmutableMapping` that come back out. Settings are written far more
often than they are read, and ``settings={"buckets": ["raw"]}`` has to type-check.
"""

#: Characters a project file cannot carry without loss.
#:
#: YAML treats CR, NEL (U+0085), LS (U+2028) and PS (U+2029) as line breaks and normalises them
#: all to ``\n``, and its reader rejects the remaining C0/C1 control characters outright. A model
#: holding any of them can be constructed but not saved and reloaded unchanged - which would
#: break the guarantee that the project file *is* the project. They are therefore rejected at the
#: point of construction rather than discovered at the point of saving.
#:
#: Tab and newline are deliberately allowed: a multi-line description is an ordinary thing to
#: write, and both survive a round-trip intact.
UNREPRESENTABLE_TEXT = re.compile("[\\x00-\\x08\\x0b-\\x1f\\x7f-\\x9f\\u2028\\u2029]")

_K = TypeVar("_K")
_V = TypeVar("_V")


def check_text(value: str) -> str:
    """Return ``value`` if a project file can carry it unchanged.

    Args:
        value: Any string bound for the model.

    Returns:
        The value, unchanged.

    Raises:
        ValueError: If the string contains a character that cannot survive serialization. The
            message names the offending code point, because such characters are usually invisible
            in the editor that introduced them.
    """
    found = UNREPRESENTABLE_TEXT.search(value)
    if found is not None:
        raise ValueError(
            f"Text contains U+{ord(found.group()):04X}, which a project file cannot represent "
            f"without loss: YAML either rejects it or rewrites it as a newline. Remove the "
            f"control character. Tab and newline are allowed."
        )
    return value


class ImmutableMapping(Mapping[_K, _V]):
    """A hashable, read-only mapping.

    Used for open-ended data the core must carry but must not interpret - chiefly
    ``Component.settings``, whose shape belongs to the owning plugin (ADR-0003). Being hashable
    keeps the enclosing frozen models usable as genuine value objects.

    Instances are treated as already-frozen by :func:`freeze` and are returned as-is by ``copy``
    and ``deepcopy``, which is what makes them safe to share as Pydantic field defaults.
    """

    __slots__ = ("_data", "_hash")

    def __init__(self, data: Mapping[_K, _V] | Iterable[tuple[_K, _V]] | None = None) -> None:
        self._data: dict[_K, _V] = {} if data is None else dict(data)
        self._hash: int | None = None

    def __getitem__(self, key: _K) -> _V:
        return self._data[key]

    def __iter__(self) -> Iterator[_K]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._data!r})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ImmutableMapping):
            return self._data == other._data
        if isinstance(other, Mapping):
            return self._data == dict(other)
        return NotImplemented

    def __hash__(self) -> int:
        if self._hash is None:
            self._hash = hash(frozenset(self._data.items()))
        return self._hash

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        return self

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        _source_type: Any,  # noqa: ANN401 - Pydantic hands us the raw annotation
        _handler: GetCoreSchemaHandler,
    ) -> core_schema.CoreSchema:
        return core_schema.no_info_plain_validator_function(
            freeze_mapping,
            serialization=core_schema.plain_serializer_function_ser_schema(
                thaw, return_schema=core_schema.any_schema(), when_used="always"
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, _schema: core_schema.CoreSchema, _handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        return {"type": "object", "additionalProperties": True}


SettingsMapping = Annotated[Mapping[str, JsonData], ImmutableMapping]
"""The annotation to use for open-ended model data.

Declared as ``Mapping`` rather than as :class:`ImmutableMapping` so that callers can pass an
ordinary ``dict`` - which is what anyone writing ``settings={"max_connections": 200}`` will do -
while the value actually stored is always a deeply frozen :class:`ImmutableMapping`. ``Mapping``
has no mutating methods, so the read side stays honest about immutability either way.
"""


def freeze(value: object) -> JsonValue:
    """Recursively convert JSON-compatible data into its immutable counterpart.

    Args:
        value: Any JSON-compatible value. Mappings become :class:`ImmutableMapping`, sequences
            become tuples, scalars are returned unchanged.

    Returns:
        The immutable equivalent of ``value``.

    Raises:
        ValueError: If ``value`` contains a type with no JSON representation, a non-string
            mapping key, or a non-finite float. Each of those would either fail to serialize or
            round-trip to something different, which would break the model's single-source-of-
            truth guarantee.
    """
    if isinstance(value, ImmutableMapping):
        return value
    if isinstance(value, Mapping):
        return freeze_mapping(value)
    if isinstance(value, str):
        return check_text(value)
    if isinstance(value, bool) or value is None or isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(
                f"Non-finite float {value!r} is not allowed in a project model. JSON has no "
                f"representation for NaN or Infinity, so the value could not survive a "
                f"round-trip through a project file."
            )
        return value
    if isinstance(value, list | tuple):
        return tuple(freeze(item) for item in value)
    raise ValueError(
        f"Value of type {type(value).__name__!r} is not JSON-compatible and cannot be stored in "
        f"the project model. Only strings, numbers, booleans, null, lists and mappings are "
        f"allowed, because every project must be serializable to a project file."
    )


def freeze_mapping(value: object) -> ImmutableMapping[str, JsonValue]:
    """Convert a mapping into a deeply immutable :class:`ImmutableMapping`.

    Args:
        value: A mapping with string keys, or ``None`` for an empty mapping.

    Returns:
        The immutable equivalent of ``value``.

    Raises:
        ValueError: If ``value`` is not a mapping, or contains a non-string key or a value that
            is not JSON-compatible.
    """
    if value is None:
        return ImmutableMapping()
    if isinstance(value, ImmutableMapping):
        return value
    if not isinstance(value, Mapping):
        raise ValueError(
            f"Expected a mapping, got {type(value).__name__!r}. Open-ended model data is always "
            f"key/value shaped so that it can be rendered into configuration files."
        )
    frozen: dict[str, JsonValue] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ValueError(
                f"Mapping key {key!r} is not a string. Project files are YAML/JSON documents, "
                f"whose object keys must be strings."
            )
        frozen[check_text(key)] = freeze(item)
    return ImmutableMapping(frozen)


def thaw(value: object) -> Any:  # noqa: ANN401 - shape is by definition not known statically
    """Recursively convert immutable model data back into plain builtins.

    This is the inverse of :func:`freeze` and is what the Pydantic serializer uses, so that
    ``model_dump`` yields ordinary ``dict``/``list`` structures suitable for YAML and JSON.

    Args:
        value: An immutable JSON value.

    Returns:
        The equivalent structure built from ``dict``, ``list`` and scalars.
    """
    if isinstance(value, ImmutableMapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value
