"""Data Platform Studio command-line interface.

The outermost layer of the architecture (ADR-0001). Exposes the ``dps`` command, which wires user
input to the plugin SDK's registry and the core's model. No business logic lives here.
"""

from __future__ import annotations

from dps.cli.main import main

__version__ = "0.2.0"

__all__ = ["__version__", "main"]
