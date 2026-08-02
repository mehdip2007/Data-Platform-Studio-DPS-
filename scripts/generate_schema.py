"""Regenerate the committed JSON Schema for the project document format.

Run with ``--check`` in CI to fail on drift instead of rewriting the file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dps.core.serialization import render_project_json_schema, write_json_schema

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "docs" / "reference" / "project-model.schema.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero if the committed schema is out of date; do not write.",
    )
    args = parser.parse_args(argv)

    relative = SCHEMA_PATH.relative_to(REPO_ROOT)

    if args.check:
        current = SCHEMA_PATH.read_text(encoding="utf-8") if SCHEMA_PATH.exists() else ""
        if current != render_project_json_schema():
            print(
                f"{relative} is out of date with the project model.\n"
                f"Run: uv run python scripts/generate_schema.py",
                file=sys.stderr,
            )
            return 1
        print(f"{relative} is up to date.")
        return 0

    if write_json_schema(SCHEMA_PATH):
        print(f"Wrote {relative}.")
    else:
        print(f"{relative} was already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
