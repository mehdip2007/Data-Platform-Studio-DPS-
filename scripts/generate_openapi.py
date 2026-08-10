"""Regenerate the committed OpenAPI schema for the HTTP API.

Run with ``--check`` in CI to fail on drift instead of rewriting the file.

The schema is committed rather than merely generated because it is a published interface. One that
is regenerated in CI and never read can change in a commit whose diff shows only Python - making
the change appear in the diff is the entire point. Same arrangement, same reason, as
``generate_schema.py``. See ADR-0013.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dps.api import create_app
from dps.core.ports import InMemoryProjectRepository

REPO_ROOT = Path(__file__).resolve().parent.parent
OPENAPI_PATH = REPO_ROOT / "docs" / "reference" / "openapi.json"


def render() -> str:
    """Render the schema exactly as it should appear on disk.

    Built with an explicit in-memory repository and no plugin discovery, so the output depends on
    the code alone. Reading ``$DPS_DATABASE_URL`` or walking the plugin path here would make the
    committed file depend on the machine that generated it, and the drift check would then fail
    for reasons that have nothing to do with the API.
    """
    app = create_app(repository=InMemoryProjectRepository())
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the schema, or check it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero if the committed schema is out of date; do not write.",
    )
    args = parser.parse_args(argv)

    relative = OPENAPI_PATH.relative_to(REPO_ROOT)
    rendered = render()

    if args.check:
        current = OPENAPI_PATH.read_text(encoding="utf-8") if OPENAPI_PATH.exists() else ""
        if current != rendered:
            print(
                f"{relative} is out of date with the API.\n"
                f"Run: uv run python scripts/generate_openapi.py",
                file=sys.stderr,
            )
            return 1
        print(f"{relative} is up to date.")
        return 0

    OPENAPI_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OPENAPI_PATH.exists() and OPENAPI_PATH.read_text(encoding="utf-8") == rendered:
        print(f"{relative} was already up to date.")
        return 0

    OPENAPI_PATH.write_text(rendered, encoding="utf-8")
    print(f"Wrote {relative}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
