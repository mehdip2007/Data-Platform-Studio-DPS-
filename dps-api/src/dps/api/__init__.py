"""The HTTP API for Data Platform Studio.

Two surfaces that do not know about each other: operations that take a project in the request body
and store nothing, and a persistence surface that stores projects and does not validate them.
Import from here; the module split keeps files reviewable, but this package is the API.

See ADR-0013 and docs/api/overview.md.
"""

from dps.api.app import API_PREFIX, create_app
from dps.api.errors import ApiError, ErrorBody

__version__ = "0.2.0"

__all__ = [
    "API_PREFIX",
    "ApiError",
    "ErrorBody",
    "__version__",
    "create_app",
]
