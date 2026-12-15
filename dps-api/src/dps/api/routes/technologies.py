"""What is installed on this server: technologies and their settings schemas.

Built over the core's ``TechnologyCatalog`` and ``SettingsSchemaResolver`` ports and nothing else
from the plugin SDK, so a manifest - file paths, capability modules, template locations - cannot
leak onto the wire: this module never holds one (ADR-0006, ADR-0017).

Read-only and stateless, like the operations. **This module must not import the repository.**

The settings schema is served for *rendering* a form. Validating settings stays the server's job,
through ``/v1/validate`` and its ``settings.schema`` rule.
"""

from __future__ import annotations

from fastapi import APIRouter

from dps.api.dependencies import CatalogDep, SettingsSchemasDep
from dps.api.errors import ApiError
from dps.api.schemas import TechnologiesResponse, TechnologyDetail, TechnologySummary
from dps.core.model import StackCategory
from dps.core.ports import TechnologyCatalog, TechnologyProfile

__all__ = ["router"]

router = APIRouter(tags=["technologies"])


def _installed(catalog: TechnologyCatalog) -> list[TechnologyProfile]:
    """Every technology the catalog knows, across every category, sorted by name."""
    profiles = [
        profile for category in StackCategory for profile in catalog.technologies_in(category)
    ]
    return sorted(profiles, key=lambda profile: profile.technology)


@router.get(
    "/technologies",
    response_model=TechnologiesResponse,
    summary="List the technologies installed on this server",
)
def list_technologies(catalog: CatalogDep, schemas: SettingsSchemasDep) -> TechnologiesResponse:
    """Every installed technology, with its category and profile.

    An empty list when no plugins are installed - "nothing is installed" is an answer, not an
    error. Fixed at server start: a plugin installed while the server runs is not listed until it
    restarts.
    """
    return TechnologiesResponse(
        technologies=[
            TechnologySummary.of(
                profile, has_settings_schema=schemas.schema_for(profile.technology) is not None
            )
            for profile in _installed(catalog)
        ]
    )


@router.get(
    "/technologies/{technology}",
    response_model=TechnologyDetail,
    summary="One installed technology, with its settings schema",
)
def get_technology(
    technology: str, catalog: CatalogDep, schemas: SettingsSchemasDep
) -> TechnologyDetail:
    """One technology and the JSON Schema for its settings.

    Raises:
        ApiError: 404 ``unknown_technology`` when nothing installed provides it.
            ``detail.available`` lists what does, so a client can offer a choice instead of an
            error - the same recovery shape as ``unknown_suggestion``.
    """
    profile = catalog.profile_for(technology)
    if profile is None:
        raise ApiError(
            404,
            "unknown_technology",
            f"No installed plugin provides technology {technology!r}. Check the spelling, or "
            f"install the plugin that provides it and restart the server - the set of "
            f"technologies is read once, at startup.",
            {
                "technology": technology,
                "available": [known.technology for known in _installed(catalog)],
            },
        )
    return TechnologyDetail.of(profile, schemas.schema_for(technology))
