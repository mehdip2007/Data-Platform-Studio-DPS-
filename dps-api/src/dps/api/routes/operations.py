"""Validate, recommend, generate - over a project in the request body.

**This module must not import the repository.** The separation of the two surfaces is structural
on purpose (ADR-0013): these operations read nothing from the store and write nothing to it, which
is what makes them safe to call on a draft that has never been saved, on every edit. If this module
ever needs the store, that ADR is being reopened, not worked around.

The handlers are ``def`` and not ``async def``. Rule evaluation and Jinja2 rendering are
synchronous CPU work, so Starlette runs them in a worker thread rather than parking the event loop
for their duration.
"""

from __future__ import annotations

from fastapi import APIRouter

from dps.api.dependencies import GeneratorDep, ProjectBody, RecommenderDep, ValidatorDep
from dps.api.errors import ApiError
from dps.api.schemas import GenerateResponse, RecommendResponse, ValidateResponse

__all__ = ["router"]

router = APIRouter(tags=["operations"])


@router.post(
    "/validate",
    response_model=ValidateResponse,
    summary="Validate a submitted project",
)
def validate(project: ProjectBody, validator: ValidatorDep) -> ValidateResponse:
    """Check a project and report every issue found.

    A project with errors is still a 200. "Your project has nine errors" is a successful answer to
    "is my project valid" - the status code says whether the question was answered, not whether
    the answer was welcome. Read ``valid``.
    """
    return ValidateResponse.of(project.name, validator.validate(project))


@router.post(
    "/recommend",
    response_model=RecommendResponse,
    summary="Suggest fixes for a submitted project",
)
def recommend(
    project: ProjectBody,
    validator: ValidatorDep,
    recommender: RecommenderDep,
) -> RecommendResponse:
    """Validate, then suggest fixes for what validation found.

    Validation happens here rather than in a separate call the client has to make first, because
    recommending against issues the client computed would mean trusting issues the server did not
    produce.

    Every suggestion offered has already been verified by applying it to a derived project and
    re-validating (ADR-0010). The derived projects are discarded - the submitted one is immutable
    and untouched.
    """
    report = validator.validate(project)
    return RecommendResponse.of(project.name, recommender.recommend(project, report.issues))


@router.post(
    "/generate",
    response_model=GenerateResponse,
    summary="Render deployment artifacts for a submitted project",
)
def generate(
    project: ProjectBody,
    validator: ValidatorDep,
    generator: GeneratorDep,
) -> GenerateResponse:
    """Validate, then render artifacts if the project is clean.

    Returns the artifacts in the body as a path-to-content mapping. Nothing is written to disk:
    the server has no output directory and no business choosing a path on the client's machine.

    Raises:
        ApiError: 422 ``validation_failed`` when the project has validation errors - generation is
            gated (ADR-0011), so there is nothing to return. 422 ``nothing_generated`` when the
            project is clean but no installed plugin had a template for any of its technologies.
            Two distinct codes because the two have completely different fixes, and a client that
            sees only a status cannot tell them apart.
    """
    report = validator.validate(project)
    if report.errors:
        raise ApiError(
            422,
            "validation_failed",
            "Cannot generate from a project with validation errors: broken output is worse than "
            "no output. Fix the errors, or call /v1/recommend for suggested fixes.",
            {"issues": [issue.model_dump() for issue in ValidateResponse.of("", report).issues]},
        )

    generated = generator.generate(project)
    if not generated.artifacts:
        raise ApiError(
            422,
            "nothing_generated",
            "The project is valid but nothing was generated: no installed plugin had a template "
            "for any of its technologies. An empty success would look like one.",
            {
                "problems": [
                    {"component_id": problem.component_id, "message": problem.message}
                    for problem in generated.problems
                ]
            },
        )

    return GenerateResponse.of(project.name, generated)
