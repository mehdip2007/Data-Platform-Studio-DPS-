"""Validation test configuration.

Shared builders live in :mod:`tests.unit.validation.builders` rather than as fixtures here. Rules
are plain objects with a ``check`` method, so a test constructs one and calls it - there is nothing
to inject, and a plain function reads better than a fixture returning a factory.
"""

from __future__ import annotations
