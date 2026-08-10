"""The two route surfaces.

They are separate modules because they are separate surfaces: operations take a project in the
body and touch no store, persistence stores projects and does not validate them. Neither imports
the other. See ADR-0013.
"""

from dps.api.routes import operations, projects

__all__ = ["operations", "projects"]
