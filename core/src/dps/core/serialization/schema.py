"""JSON Schema for the project document format.

The schema is generated from the model rather than written by hand, so it cannot describe a
format the code does not implement. It is committed to the repository and CI fails when the two
disagree - the check exists because a published schema that has quietly fallen behind the code is
worse than no schema at all.

It is also what makes hand-editing a project file bearable: editors that understand
``$schema`` give completion and inline validation from it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dps.core.model.project import SCHEMA_VERSION, Project

__all__ = ["SCHEMA_ID", "project_json_schema", "render_project_json_schema", "write_json_schema"]

SCHEMA_ID = f"https://dps.dev/schemas/project/v{SCHEMA_VERSION}.json"


def project_json_schema() -> dict[str, Any]:
    """Generate the JSON Schema describing a valid project document.

    Returns:
        A JSON Schema document in validation mode - that is, describing what may be *written*
        in a project file, which is what an editor needs.
    """
    schema = Project.model_json_schema(mode="validation")
    # Generated keys come first so the document-level identity below deliberately wins: Pydantic
    # names the root schema after the class ("Project"), which is not what a user sees in an
    # editor's schema picker.
    return {
        **schema,
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SCHEMA_ID,
        "title": "Data Platform Studio project",
        "description": (
            "The Canonical Project Model: the single source of truth from which DPS generates "
            "every artifact."
        ),
    }


def render_project_json_schema() -> str:
    """Render the JSON Schema as canonical text.

    Keys are sorted so the committed file changes only when the schema itself changes, not when
    an unrelated edit happens to reorder a field.

    Returns:
        JSON text, terminated by a newline.
    """
    return json.dumps(project_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_json_schema(path: str | Path) -> bool:
    """Write the JSON Schema to ``path`` if it differs from what is already there.

    Args:
        path: Destination file.

    Returns:
        True if the file was created or changed, False if it was already up to date. CI uses the
        return value to fail on drift; the generation script uses it to report what it did.

    Raises:
        OSError: If the file cannot be read or written.
    """
    destination = Path(path)
    rendered = render_project_json_schema()
    if destination.exists() and destination.read_text(encoding="utf-8") == rendered:
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(rendered, encoding="utf-8")
    return True
