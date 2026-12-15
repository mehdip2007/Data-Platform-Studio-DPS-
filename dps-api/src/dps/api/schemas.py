"""What crosses the wire.

One rule governs this module: **there is no model of a project here.** A project on the wire is
the canonical document - the JSON form of ``dps.project.yaml``, the one
``docs/reference/project-model.schema.json`` describes - carried as opaque JSON and turned into a
``Project`` by the codec. A second definition of a project is a second thing to keep in sync, and
the round-trip guarantee the system rests on (ADR-0004) would stop at the HTTP boundary.

Everything modelled here is something that has no document form: reports, suggestions, version
listings. See ADR-0003 and ADR-0013.
"""

from __future__ import annotations

# Every name used inside a pydantic annotation must be importable at *runtime*: pydantic resolves
# those annotations when the model class is built, not when a type checker reads them.
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field, field_serializer

if TYPE_CHECKING:
    from collections.abc import Mapping

    from dps.core.issues import Issue
    from dps.core.ports import ProjectInfo, ProjectVersionInfo, TechnologyProfile
    from dps.generation.report import GenerationReport
    from dps.recommendation.report import RecommendationReport
    from dps.validation.report import ValidationReport

__all__ = [
    "ApplyRequest",
    "GenerateResponse",
    "IssueModel",
    "ProjectDocument",
    "ProjectRequest",
    "ProjectSummary",
    "ProjectsResponse",
    "RecommendResponse",
    "SavedVersion",
    "TechnologiesResponse",
    "TechnologyDetail",
    "TechnologySummary",
    "ValidateResponse",
    "VersionEntry",
    "VersionsResponse",
]

_DOCUMENT_DESCRIPTION = (
    "A canonical project document: the JSON form of dps.project.yaml, described by "
    "docs/reference/project-model.schema.json. It carries its own schema_version."
)


class ProjectRequest(BaseModel):
    """The body of every operation and of a save."""

    project: dict[str, Any] = Field(description=_DOCUMENT_DESCRIPTION)


class ProjectDocument(BaseModel):
    """A project on its way out, in exactly the form it can be sent back in."""

    project: dict[str, Any] = Field(description=_DOCUMENT_DESCRIPTION)


class ApplyRequest(BaseModel):
    """The body of ``POST /v1/recommend/apply``.

    Both fields are required, and the draft is one of them: the server holds no project, so
    applying a suggestion means sending back the thing it should be applied to (ADR-0015).
    """

    project: dict[str, Any] = Field(description=_DOCUMENT_DESCRIPTION)
    suggestion_id: str = Field(
        description=(
            "The id of a suggestion from a /v1/recommend run over this same project. Ids are "
            "computed from the project they were proposed for, so one taken from an earlier "
            "draft will not resolve after the draft changes."
        )
    )


class IssueModel(BaseModel):
    """One validation issue."""

    rule: str
    severity: str
    message: str
    remedy: str
    components: list[str]
    path: str

    @classmethod
    def of(cls, issue: Issue) -> IssueModel:
        """Render a core issue."""
        return cls(
            rule=issue.rule,
            severity=str(issue.severity),
            message=issue.message,
            remedy=issue.remedy,
            components=list(issue.components),
            path=issue.path,
        )


class ValidateResponse(BaseModel):
    """The answer to "is this project valid"."""

    project: str
    valid: bool
    summary: str
    issues: list[IssueModel]

    @classmethod
    def of(cls, name: str, report: ValidationReport) -> ValidateResponse:
        """Render a validation report.

        ``valid`` follows ``ValidationReport.is_valid``: warnings and infos do not make a project
        invalid, only errors do.
        """
        return cls(
            project=name,
            valid=report.is_valid,
            summary=report.summary(),
            issues=[IssueModel.of(issue) for issue in report.issues],
        )


class SuggestionModel(BaseModel):
    """One offered suggestion. Applying it is the client's job - the server holds no draft."""

    id: str
    rule: str
    summary: str
    components: list[str]


class RejectedModel(BaseModel):
    """A suggestion that was proposed and then held back, with what applying it would have broken.

    Reported rather than hidden so a rule author can see their own rule misfiring.
    """

    id: str
    reason: str


class RecommendResponse(BaseModel):
    """Suggestions, and what did not survive verification."""

    project: str
    summary: str
    suggestions: list[SuggestionModel]
    rejected: list[RejectedModel]

    @classmethod
    def of(cls, name: str, report: RecommendationReport) -> RecommendResponse:
        """Render a recommendation report."""
        return cls(
            project=name,
            summary=report.summary(),
            suggestions=[
                SuggestionModel(
                    id=suggestion.id,
                    rule=suggestion.rule,
                    summary=suggestion.summary,
                    components=list(suggestion.components),
                )
                for suggestion in report.suggestions
            ],
            rejected=[
                RejectedModel(id=rejection.suggestion.id, reason=rejection.reason)
                for rejection in report.rejected
            ],
        )


class GenerationProblemModel(BaseModel):
    """One thing that stopped a component, or the whole run, from generating."""

    component_id: str | None
    message: str


class GenerateResponse(BaseModel):
    """Rendered artifacts, as paths to content.

    Nothing is written to disk: the server has no output directory and no business choosing a path
    on the client's machine.
    """

    project: str
    artifacts: dict[str, str]
    problems: list[GenerationProblemModel]

    @classmethod
    def of(cls, name: str, report: GenerationReport) -> GenerateResponse:
        """Render a generation report."""
        return cls(
            project=name,
            artifacts=dict(report.artifacts),
            problems=[
                GenerationProblemModel(component_id=problem.component_id, message=problem.message)
                for problem in report.problems
            ],
        )


class _Stamped(BaseModel):
    """Mixin for models carrying a stored timestamp."""

    @field_serializer("created_at", "last_modified", check_fields=False)
    def _utc(self, moment: datetime) -> str:
        """Render as UTC to the second, matching what ``dps projects`` prints.

        Converted explicitly rather than assumed: the store guarantees aware datetimes, and
        emitting a local-time string from one would be a quiet lie about what is recorded.
        """
        return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class SavedVersion(_Stamped):
    """The version a save produced.

    ``version`` and ``version_number`` are not the same number. The first is the author's own
    string and is *not* unique - nothing requires changing it between saves. The second is the
    repository's counter and is the only unambiguous address for a version.
    """

    name: str
    version: str
    version_number: int
    schema_version: int
    created_at: datetime

    @classmethod
    def of(cls, info: ProjectVersionInfo) -> SavedVersion:
        """Render stored-version metadata."""
        return cls(
            name=info.name,
            version=info.version,
            version_number=info.version_number,
            schema_version=info.schema_version,
            created_at=info.created_at,
        )


class VersionEntry(_Stamped):
    """One entry in a project's history. The name lives on the response, not on every row."""

    version_number: int
    version: str
    schema_version: int
    created_at: datetime

    @classmethod
    def of(cls, info: ProjectVersionInfo) -> VersionEntry:
        """Render one history entry."""
        return cls(
            version_number=info.version_number,
            version=info.version,
            schema_version=info.schema_version,
            created_at=info.created_at,
        )


class VersionsResponse(BaseModel):
    """A project's history, newest first."""

    name: str
    versions: list[VersionEntry]

    @classmethod
    def of(cls, name: str, infos: tuple[ProjectVersionInfo, ...]) -> VersionsResponse:
        """Render a version listing."""
        return cls(name=name, versions=[VersionEntry.of(info) for info in infos])


class ProjectSummary(_Stamped):
    """One project in a listing."""

    name: str
    latest_version: str
    version_count: int
    last_modified: datetime

    @classmethod
    def of(cls, info: ProjectInfo) -> ProjectSummary:
        """Render a project summary."""
        return cls(
            name=info.name,
            latest_version=info.latest_version,
            version_count=info.version_count,
            last_modified=info.last_modified,
        )


class ProjectsResponse(BaseModel):
    """Every project in the store, ordered by name.

    An empty store is this with an empty list, not a 404: "nothing stored yet" is an answer.
    """

    projects: list[ProjectSummary]

    @classmethod
    def of(cls, infos: tuple[ProjectInfo, ...]) -> ProjectsResponse:
        """Render a project listing."""
        return cls(projects=[ProjectSummary.of(info) for info in infos])


class TechnologySummary(BaseModel):
    """One installed technology, as the catalog port sees it - never as its manifest (ADR-0017)."""

    technology: str = Field(description="The value a component carries in `technology`.")
    category: str = Field(description="The stack layer, a StackCategory value.")
    profile: str | None = Field(description="An advisory deployment hint, or null for none.")
    has_settings_schema: bool = Field(
        description="Whether GET /v1/technologies/{technology} will return a settings schema."
    )

    @classmethod
    def of(cls, profile: TechnologyProfile, *, has_settings_schema: bool) -> TechnologySummary:
        """Render a catalog profile."""
        return cls(
            technology=profile.technology,
            category=profile.category.value,
            profile=None if profile.profile is None else profile.profile.value,
            has_settings_schema=has_settings_schema,
        )


class TechnologiesResponse(BaseModel):
    """Every technology installed on this server, sorted by name."""

    technologies: list[TechnologySummary]


class TechnologyDetail(BaseModel):
    """One technology with its settings schema.

    The schema is for rendering a form. It is not a client-side validator: ``/v1/validate``'s
    ``settings.schema`` rule is the only authority on whether settings are acceptable (ADR-0017).
    """

    technology: str
    category: str
    profile: str | None
    settings_schema: dict[str, Any] | None = Field(
        description="The plugin's JSON Schema for this technology's settings, as shipped, or null."
    )

    @classmethod
    def of(cls, profile: TechnologyProfile, schema: Mapping[str, Any] | None) -> TechnologyDetail:
        """Render a catalog profile and its schema."""
        return cls(
            technology=profile.technology,
            category=profile.category.value,
            profile=None if profile.profile is None else profile.profile.value,
            settings_schema=None if schema is None else dict(schema),
        )
