"""Reading and writing project files.

Serialization is separated from the model on purpose: the model describes what a platform *is*,
the codec describes how that is written down. Keeping them apart means the on-disk format can
change - a second format, a different key order, a new header - without touching a single
invariant.

The canonical format is YAML (ADR-0004). Projects are Git-native, so the format that matters is
the one a human reviews in a pull request. JSON is supported for API payloads, where readability
is not the point.

Output is deterministic: field order is the model's declaration order, defaults are omitted, and
nothing is sorted alphabetically. Two runs on the same project produce byte-identical files, so a
regenerated project file shows a diff only where the architecture actually changed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from dps.core.errors import ProjectDecodeError
from dps.core.model.project import Project
from dps.core.serialization.migrations import migrate

__all__ = [
    "dump_project",
    "dump_project_json",
    "load_project",
    "load_project_text",
    "project_from_document",
    "project_to_document",
    "save_project",
]

_ENCODING = "utf-8"


def project_to_document(project: Project) -> dict[str, Any]:
    """Convert a project into a plain, JSON-compatible document.

    Defaults and ``None`` values are omitted so that a project file states only what the author
    actually decided. ``schema_version`` is the deliberate exception: it is always written, and
    written first, because a document that does not declare its version cannot be migrated
    reliably later.

    Args:
        project: The project to convert.

    Returns:
        A document built from ``dict``, ``list`` and scalars.
    """
    document: dict[str, Any] = project.model_dump(
        mode="json", exclude_defaults=True, exclude_none=True
    )
    document.pop("schema_version", None)
    return {"schema_version": project.schema_version, **document}


def project_from_document(document: Any) -> Project:  # noqa: ANN401 - accepts any decoded document
    """Build a project from a plain document, migrating it first if it is older.

    Args:
        document: A decoded project document.

    Returns:
        The validated project.

    Raises:
        ProjectDecodeError: If the document is not a mapping.
        UnsupportedSchemaVersionError: If the document's schema version cannot be reached from
            this build.
        pydantic.ValidationError: If the document is well-formed but not a valid project.
    """
    if not isinstance(document, dict):
        raise ProjectDecodeError(
            f"expected a mapping at the top level, got {type(document).__name__}"
        )
    return Project.model_validate(migrate(document))


def dump_project(project: Project) -> str:
    """Render a project as canonical YAML.

    Args:
        project: The project to render.

    Returns:
        YAML text, terminated by a newline.
    """
    return yaml.safe_dump(
        project_to_document(project),
        sort_keys=False,
        default_flow_style=False,
        allow_unicode=True,
        indent=2,
        width=100,
    )


def dump_project_json(project: Project, *, indent: int = 2) -> str:
    """Render a project as JSON, for API payloads.

    Args:
        project: The project to render.
        indent: Indentation width; pass ``0`` for compact output.

    Returns:
        JSON text.
    """
    return json.dumps(
        project_to_document(project),
        indent=indent or None,
        ensure_ascii=False,
        separators=None if indent else (",", ":"),
    )


def load_project_text(text: str) -> Project:
    """Parse a project from YAML or JSON text.

    One function handles both because YAML is a superset of JSON, so the YAML parser reads either.

    Args:
        text: The document text.

    Returns:
        The validated project.

    Raises:
        ProjectDecodeError: If the text is not well-formed YAML/JSON, or is not a mapping.
        UnsupportedSchemaVersionError: If the document's schema version cannot be reached from
            this build.
        pydantic.ValidationError: If the document is well-formed but not a valid project.
    """
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ProjectDecodeError(f"malformed YAML/JSON ({exc})") from exc
    return project_from_document(document)


def load_project(path: str | Path) -> Project:
    """Read a project from a file.

    Args:
        path: Path to a ``.yaml``, ``.yml`` or ``.json`` project file.

    Returns:
        The validated project.

    Raises:
        OSError: If the file cannot be read.
        ProjectDecodeError: If the file is not well-formed YAML/JSON, or is not a mapping.
        UnsupportedSchemaVersionError: If the document's schema version cannot be reached from
            this build.
        pydantic.ValidationError: If the document is well-formed but not a valid project.
    """
    return load_project_text(Path(path).read_text(encoding=_ENCODING))


def save_project(project: Project, path: str | Path) -> None:
    """Write a project to a file, choosing the format from the extension.

    Args:
        project: The project to write.
        path: Destination path. ``.json`` produces JSON; anything else produces YAML.

    Raises:
        OSError: If the file cannot be written.
    """
    destination = Path(path)
    text = (
        dump_project_json(project) + "\n"
        if destination.suffix.lower() == ".json"
        else dump_project(project)
    )
    destination.write_text(text, encoding=_ENCODING)
