"""The ``dps`` command-line interface.

The CLI is the outermost layer of the architecture (ADR-0001). It wires user input to the plugin
SDK's registry and the core's model, and it prints results. No business logic lives here.

Subcommands:

- ``dps plugins list``      - discovered plugins, their source, and any shadowing.
- ``dps plugins show NAME`` - one plugin's manifest.
- ``dps plugins lint``      - problems: plugins that failed to load, and non-fatal warnings.
- ``dps validate [FILE]``   - what is wrong with a project, and why.
- ``dps recommend [FILE]``  - fixes the validator's issues suggest, and a way to accept one.
- ``dps generate [FILE] -o DIR`` - render a validated project into Docker Compose artifacts.
- ``dps projects ...``       - save, list and load projects from the versioned store.
- ``dps serve``             - run the HTTP API (M6 increment 2, ADR-0013).
- ``dps deploy|status|teardown [FILE]`` - run a project with Docker Compose (M9, ADR-0021).

The interface is deliberately stdlib-only (``argparse``) to keep the dependency surface minimal.

``dps projects`` is the one group that touches an async API. The bridge is a single
``asyncio.run`` at this outermost boundary (ADR-0012); nothing below the CLI is synchronous, and
nothing above it needs to know that.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING

from dps.backend import SqlAlchemyProjectRepository, create_engine, database_url
from dps.cli.deploy import DEPLOY_COMMANDS, add_deploy_parsers, run_deploy_command
from dps.core.errors import DpsError, ProjectNotFoundError
from dps.core.issues import Severity
from dps.core.serialization import dump_project, load_project, save_project
from dps.deployment import Deployer, DockerComposeRunner
from dps.generation import Generator
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import EntryPointSource, FilesystemSource, PluginSource
from dps.recommendation import Recommender
from dps.validation import Validator

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from datetime import datetime

    from dps.core.model import Project
    from dps.core.ports import ProjectRepository
    from dps.deployment import ComposeRunner
    from dps.generation import GenerationReport
    from dps.recommendation import RecommendationReport
    from dps.validation import ValidationReport

__all__ = ["main"]

#: What ``dps validate`` reads when given no path. The name the codec writes by default.
DEFAULT_PROJECT_FILE = "dps.project.yaml"

#: Where `dps serve` looks for a built Wizard when --frontend is not given (ADR-0018).
FRONTEND_DIR_ENV = "DPS_FRONTEND_DIR"


def main(
    argv: Sequence[str] | None = None,
    registry: Registry | None = None,
    repository: ProjectRepository | None = None,
    runner: ComposeRunner | None = None,
) -> int:
    """Entry point for the ``dps`` command.

    Args:
        argv: Command-line arguments, excluding the program name. ``None`` means ``sys.argv[1:]``.
        registry: An explicit registry, bypassing discovery configuration. The injection seam that
            lets the CLI be tested without depending on what happens to be installed on the
            machine running the tests.
        repository: An explicit project store, bypassing ``$DPS_DATABASE_URL``. The same seam for
            the same reason: the CLI's tests should not need a database.
        runner: An explicit ``docker compose`` runner for the deploy commands. The same seam
            again: the CLI's tests must not need Docker (ADR-0021).

    Returns:
        A process exit code.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # The four registry-only commands dispatch through a table rather than a fifth `if`: they all
    # take the same two arguments, and the chain was long enough to trip the return-count limit
    # once `serve` joined it.
    over_registry: dict[str, Callable[[argparse.Namespace, Registry | None], int]] = {
        "plugins": _run_plugins,
        "validate": _run_validate,
        "recommend": _run_recommend,
        "generate": _run_generate,
    }
    handler = over_registry.get(args.command)
    if handler is not None:
        return handler(args, registry)
    if args.command == "projects":
        return _run_projects(args, repository)
    if args.command == "serve":
        return _run_serve(args, registry, repository)
    if args.command in DEPLOY_COMMANDS:
        return _run_deploy(args, registry, runner)

    parser.print_help()
    return 0


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--plugin-path",
        action="append",
        metavar="DIR",
        default=[],
        help="Additional directory to search, ahead of the defaults. Repeatable.",
    )
    common.add_argument(
        "--strict-plugins",
        action="store_true",
        help="Fail on plugin load failures and on name conflicts between sources (for CI).",
    )

    parser = argparse.ArgumentParser(
        prog="dps",
        description="Data Platform Studio: design, validate, and generate data platforms.",
    )
    subparsers = parser.add_subparsers(dest="command")

    plugins = subparsers.add_parser("plugins", help="Discover and inspect plugins.")
    plugins_sub = plugins.add_subparsers(dest="plugins_command", required=True)

    plugins_sub.add_parser("list", parents=[common], help="List discovered plugins.")
    plugins_sub.add_parser("lint", parents=[common], help="Report plugin problems.")
    show = plugins_sub.add_parser("show", parents=[common], help="Show one plugin's manifest.")
    show.add_argument("name", help="The plugin name (Component.technology value).")

    validate = subparsers.add_parser(
        "validate",
        parents=[common],
        help="Check a project and explain what is wrong with it.",
    )
    validate.add_argument(
        "project",
        nargs="?",
        default=DEFAULT_PROJECT_FILE,
        help=f"Project file to check (default: {DEFAULT_PROJECT_FILE}).",
    )
    validate.add_argument(
        "--warnings-as-errors",
        action="store_true",
        help="Exit non-zero on warnings too, not just errors.",
    )

    recommend = subparsers.add_parser(
        "recommend",
        parents=[common],
        help="Propose fixes for a project's validation issues.",
    )
    recommend.add_argument(
        "project",
        nargs="?",
        default=DEFAULT_PROJECT_FILE,
        help=f"Project file to check (default: {DEFAULT_PROJECT_FILE}).",
    )
    recommend.add_argument(
        "--accept",
        metavar="ID",
        help="Apply one suggestion by id and save the project. Not applying is how you reject one.",
    )
    recommend.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="Where to save with --accept (default: overwrite the project file).",
    )

    generate = subparsers.add_parser(
        "generate",
        parents=[common],
        help="Render a validated project into deployment artifacts.",
    )
    generate.add_argument(
        "project",
        nargs="?",
        default=DEFAULT_PROJECT_FILE,
        help=f"Project file to generate from (default: {DEFAULT_PROJECT_FILE}).",
    )
    generate.add_argument(
        "-o",
        "--output",
        metavar="DIR",
        required=True,
        help="Directory to write artifacts into. Created if absent; overwritten wholesale.",
    )

    _add_projects_parser(subparsers)
    _add_serve_parser(subparsers, common)
    add_deploy_parsers(subparsers, common, DEFAULT_PROJECT_FILE)

    return parser


def _add_serve_parser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
    common: argparse.ArgumentParser,
) -> None:
    """Build ``dps serve``."""
    serve = subparsers.add_parser(
        "serve",
        parents=[common],
        help="Run the HTTP API.",
        description=(
            "Run the HTTP API. Nothing is authenticated, which is why this binds loopback by "
            "default; see docs/api/limitations.md before changing that."
        ),
    )
    serve.add_argument(
        "--database-url",
        metavar="URL",
        help="Async SQLAlchemy URL for the project store. Overrides $DPS_DATABASE_URL.",
    )
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        help=(
            "Interface to bind (default: 127.0.0.1). Every endpoint is open, including DELETE, "
            "so binding a public interface exposes the store to anyone who can reach the port."
        ),
    )
    serve.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000).")
    serve.add_argument(
        "--reload",
        action="store_true",
        help="Restart on source changes. Development only; cannot be combined with --frontend.",
    )
    serve.add_argument(
        "--frontend",
        metavar="DIR",
        default=None,
        help=(
            "Also serve a built Wizard (the output of `make frontend-build`, i.e. frontend/dist) "
            "from the same origin. Overrides $DPS_FRONTEND_DIR."
        ),
    )


def _add_projects_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Build ``dps projects`` and its subcommands.

    Split out of :func:`_build_parser` rather than inlined: five subcommands of its own would make
    one function that does nothing but configure argparse the longest in the module.
    """
    projects = subparsers.add_parser(
        "projects",
        help="Save, list and load projects from the versioned store.",
    )
    projects.add_argument(
        "--database-url",
        metavar="URL",
        help=(
            "Async SQLAlchemy URL for the project store. Overrides $DPS_DATABASE_URL. "
            "There is no default: silently writing to a local database when the intended one "
            "was not configured is worse than refusing."
        ),
    )
    actions = projects.add_subparsers(dest="projects_command", required=True)

    save = actions.add_parser("save", help="Store a project file as a new version.")
    save.add_argument(
        "project",
        nargs="?",
        default=DEFAULT_PROJECT_FILE,
        help=f"Project file to store (default: {DEFAULT_PROJECT_FILE}).",
    )
    save.add_argument(
        "--expect-version",
        type=int,
        metavar="N",
        help=(
            "Refuse the save unless N is the newest version number. Use 0 to require that the "
            "project does not exist yet. Without this the save appends unconditionally, which is "
            "usually what a single author wants; with it, a save that would silently revert "
            "someone else's is refused instead."
        ),
    )

    actions.add_parser("list", help="Every project in the store.")

    versions = actions.add_parser("versions", help="Every version of one project, newest first.")
    versions.add_argument("name", help="The project's name.")

    load = actions.add_parser("load", help="Write a stored project out as YAML.")
    load.add_argument("name", help="The project's name.")
    load.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="Where to write it. Default is stdout, so nothing is overwritten by accident.",
    )
    # Mutually exclusive: the two address a version in different vocabularies, and accepting both
    # would mean silently preferring one over what the user also asked for.
    which = load.add_mutually_exclusive_group()
    which.add_argument(
        "--version",
        metavar="V",
        help="The author's version string. Resolves to the newest version carrying it.",
    )
    which.add_argument(
        "--version-number",
        metavar="N",
        type=int,
        help="The store's own counter, from `dps projects versions`. Addresses exactly one.",
    )

    delete = actions.add_parser("delete", help="Remove a project and every version of it.")
    delete.add_argument("name", help="The project's name.")
    delete.add_argument(
        "--yes",
        action="store_true",
        help="Confirm the deletion. Required, because there is no undo.",
    )


def _sources_for(args: argparse.Namespace) -> list[PluginSource]:
    """Build the discovery sources the flags ask for, in precedence order.

    ``--plugin-path`` entries are searched before the defaults, and filesystem before entry
    points, so a locally checked-out plugin overrides an installed one.
    """
    paths = [Path(p) for p in args.plugin_path]
    return [FilesystemSource(paths), EntryPointSource()]


def _registry_for(args: argparse.Namespace) -> Registry:
    return Registry(sources=_sources_for(args), strict=args.strict_plugins)


def _run_plugins(args: argparse.Namespace, registry: Registry | None) -> int:
    registry = registry if registry is not None else _registry_for(args)
    try:
        registry.load()
    # Top-level CLI boundary: report the problem, never show a user a traceback.
    except Exception as exc:
        print(f"dps: {exc}", file=sys.stderr)
        return 1

    if args.plugins_command == "list":
        return _print_plugin_list(registry)
    if args.plugins_command == "lint":
        return _print_plugin_lint(registry)
    return _print_plugin_show(registry, args.name)


def _print_plugin_list(registry: Registry) -> int:
    plugins = registry.plugins()
    if not plugins:
        print("No plugins discovered.")
        print(
            "DPS looks in --plugin-path, ./plugins/, ~/.dps/plugins/, $DPS_PLUGIN_PATH, and "
            "installed entry points."
        )
    else:
        name_width = max(len(p.manifest.name) for p in plugins)
        for plugin in plugins:
            shadowed = ""
            if plugin.shadowed_by:
                shadowed = f"  (shadowed by: {', '.join(plugin.shadowed_by)})"
            print(f"{plugin.manifest.name:<{name_width}}  {plugin.manifest.category}{shadowed}")
            print(f"{'':<{name_width}}  source: {plugin.source}")

    _report_problems(registry)
    return 0


def _print_plugin_lint(registry: Registry) -> int:
    """Report every problem, and exit non-zero if there was one."""
    problems = _report_problems(registry)
    if problems == 0:
        print(f"{len(registry)} plugin(s) discovered, no problems found.")
        return 0
    return 1


def _report_problems(registry: Registry) -> int:
    """Print load failures and warnings to stderr. Returns how many were printed."""
    failures = registry.load_failures()
    warned = [p for p in registry.plugins() if p.warnings]
    for failure in failures:
        print(f"dps: plugin not loaded: {failure}", file=sys.stderr)
    for plugin in warned:
        for warning in plugin.warnings:
            print(f"dps: {plugin.manifest.name}: {warning}", file=sys.stderr)
    return len(failures) + sum(len(p.warnings) for p in warned)


def _print_plugin_show(registry: Registry, name: str) -> int:
    plugin = registry.get(name)
    if plugin is None:
        print(f"dps: no plugin named {name!r}.", file=sys.stderr)
        return 1

    manifest = plugin.manifest
    print(f"name: {manifest.name}")
    print(f"version: {manifest.version}")
    print(f"manifest_version: {manifest.manifest_version}")
    print(f"category: {manifest.category}")
    if manifest.profile_raw is not None:
        known = "" if manifest.profile is not None else "  (unknown, treated as no hint)"
        print(f"profile: {manifest.profile_raw}{known}")
    if manifest.requires_dps is not None:
        print(f"requires_dps: {manifest.requires_dps}")
    if manifest.has_settings_schema:
        source = manifest.settings_schema_path or "(inline)"
        print(f"settings_schema: {source}")
    if manifest.python_module is not None:
        print(f"python_module: {manifest.python_module}")
    if manifest.templates:
        print("templates:")
        for target, path in sorted(manifest.templates.items()):
            print(f"  {target}: {path}")
    print(f"source: {plugin.source}")
    if plugin.shadowed_by:
        print(f"shadowed_by: {', '.join(plugin.shadowed_by)}")
    return 0


# --------------------------------------------------------------------------- #
# validate                                                                     #
# --------------------------------------------------------------------------- #


def _run_validate(args: argparse.Namespace, registry: Registry | None) -> int:
    """Load a project, validate it, print the report."""
    path = Path(args.project)
    if not path.is_file():
        print(f"dps: no project file at {path}.", file=sys.stderr)
        if args.project == DEFAULT_PROJECT_FILE:
            print(
                f"dps: pass a path, or create {DEFAULT_PROJECT_FILE} in this directory.",
                file=sys.stderr,
            )
        return 1

    try:
        project = load_project(path)
    # A malformed project file is a user error, not a crash: DpsError covers decode and schema
    # problems, ValueError covers the ValidationError pydantic raises for an invalid document.
    except (DpsError, ValueError) as exc:
        print(f"dps: could not read {path}:\n{exc}", file=sys.stderr)
        return 1

    registry = registry if registry is not None else _registry_for(args)
    report = Validator(catalog=registry, settings=registry, component_rules=registry).validate(
        project
    )

    _print_report(report, project.name)
    _report_problems(registry)

    if report.errors:
        return 1
    return 1 if args.warnings_as_errors and report.warnings else 0


_SEVERITY_MARK = {Severity.ERROR: "E", Severity.WARNING: "W", Severity.INFO: "i"}


def _print_report(report: ValidationReport, project_name: str) -> int:
    """Print the report grouped by component, with the remedy on its own line."""
    if not report.issues:
        print(f"{project_name}: {report.summary()}")
        return 0

    for component_id, issues in report.by_component().items():
        print(f"\n{component_id or '(project)'}")
        for issue in issues:
            mark = _SEVERITY_MARK[issue.severity]
            where = f" [{issue.path}]" if issue.path else ""
            print(f"  {mark}  {issue.rule}{where}")
            print(f"     {issue.message}")
            if issue.remedy:
                print(f"     -> {issue.remedy}")
    print(f"\n{project_name}: {report.summary()}")
    return 0


# --------------------------------------------------------------------------- #
# recommend                                                                    #
# --------------------------------------------------------------------------- #


def _run_recommend(args: argparse.Namespace, registry: Registry | None) -> int:
    """Load a project, propose fixes for its validation issues, print or apply one."""
    path = Path(args.project)
    if not path.is_file():
        print(f"dps: no project file at {path}.", file=sys.stderr)
        if args.project == DEFAULT_PROJECT_FILE:
            print(
                f"dps: pass a path, or create {DEFAULT_PROJECT_FILE} in this directory.",
                file=sys.stderr,
            )
        return 1

    try:
        project = load_project(path)
    except (DpsError, ValueError) as exc:
        print(f"dps: could not read {path}:\n{exc}", file=sys.stderr)
        return 1

    registry = registry if registry is not None else _registry_for(args)
    validator = Validator(catalog=registry, settings=registry, component_rules=registry)
    issues = validator.validate(project).issues
    report = Recommender(catalog=registry, validator=validator).recommend(project, issues)

    if args.accept is not None:
        return _accept_suggestion(report, project, path, args)

    _print_recommendation_report(report)
    _report_problems(registry)
    return 0


def _accept_suggestion(
    report: RecommendationReport, project: Project, path: Path, args: argparse.Namespace
) -> int:
    """Apply one suggestion by id and save the result."""
    suggestion = report.by_id(args.accept)
    if suggestion is None:
        print(
            f"dps: no suggestion {args.accept!r}. Run 'dps recommend' to see available ids.",
            file=sys.stderr,
        )
        return 1

    updated = suggestion.apply(project)
    output = Path(args.output) if args.output else path
    save_project(updated, output)
    print(f"dps: applied {suggestion.id!r}, wrote {output}.")
    return 0


def _print_recommendation_report(report: RecommendationReport) -> None:
    """Print every suggestion, rejection and failure, then a one-line summary."""
    for suggestion in report.suggestions:
        print(f"\n{suggestion.id}")
        print(f"  {suggestion.summary}")
        if suggestion.components:
            print(f"  components: {', '.join(suggestion.components)}")

    for rejected in report.rejected:
        print(f"\n{rejected.suggestion.id}  (rejected)")
        print(f"  {rejected.suggestion.summary}")
        print(f"  -> {rejected.reason}")

    for failure in report.failures:
        mark = _SEVERITY_MARK[failure.severity]
        print(f"\n{mark}  {failure.rule}")
        print(f"  {failure.message}")

    print(f"\n{report.summary()}")
    if report.suggestions:
        print("accept one with: dps recommend --accept ID")


# --------------------------------------------------------------------------- #
# generate                                                                     #
# --------------------------------------------------------------------------- #


def _run_generate(args: argparse.Namespace, registry: Registry | None) -> int:
    """Load a project, validate it, and if clean render deployment artifacts."""
    path = Path(args.project)
    if not path.is_file():
        print(f"dps: no project file at {path}.", file=sys.stderr)
        if args.project == DEFAULT_PROJECT_FILE:
            print(
                f"dps: pass a path, or create {DEFAULT_PROJECT_FILE} in this directory.",
                file=sys.stderr,
            )
        return 1

    try:
        project = load_project(path)
    except (DpsError, ValueError) as exc:
        print(f"dps: could not read {path}:\n{exc}", file=sys.stderr)
        return 1

    registry = registry if registry is not None else _registry_for(args)
    report = Validator(catalog=registry, settings=registry, component_rules=registry).validate(
        project
    )

    if report.errors:
        print("dps: cannot generate from a project with validation errors:", file=sys.stderr)
        _print_report(report, project.name)
        return 1

    gen_report = Generator(templates=registry).generate(project)

    if not gen_report.artifacts:
        _print_generation_problems(gen_report)
        print("dps: nothing was generated.", file=sys.stderr)
        return 1

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    for rel_path, content in gen_report.artifacts.items():
        destination = output / rel_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        print(f"wrote {destination}")

    _print_generation_problems(gen_report)
    _report_problems(registry)
    return 0


def _run_deploy(
    args: argparse.Namespace, registry: Registry | None, runner: ComposeRunner | None
) -> int:
    """Load a project and hand it to the deployer, wired with the real runner by default."""
    project = _load_or_report(args.project)
    if project is None:
        return 1
    registry = registry if registry is not None else _registry_for(args)
    deployer = Deployer(
        validator=Validator(catalog=registry, settings=registry, component_rules=registry),
        generator=Generator(templates=registry),
        runner=runner if runner is not None else DockerComposeRunner(),
    )
    return run_deploy_command(args, project, deployer, _print_report)


def _load_or_report(project_arg: str) -> Project | None:
    """Load the project file, or print why it cannot be and return ``None``."""
    path = Path(project_arg)
    if not path.is_file():
        print(f"dps: no project file at {path}.", file=sys.stderr)
        if project_arg == DEFAULT_PROJECT_FILE:
            print(
                f"dps: pass a path, or create {DEFAULT_PROJECT_FILE} in this directory.",
                file=sys.stderr,
            )
        return None
    try:
        return load_project(path)
    except (DpsError, ValueError) as exc:
        print(f"dps: could not read {path}:\n{exc}", file=sys.stderr)
        return None


def _print_generation_problems(report: GenerationReport) -> None:
    """Print generation problems to stderr, one per line, naming the component."""
    for problem in report.problems:
        where = f"[{problem.component_id}] " if problem.component_id else ""
        print(f"dps: {where}{problem.message}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# projects                                                                     #
# --------------------------------------------------------------------------- #


def _run_projects(args: argparse.Namespace, repository: ProjectRepository | None) -> int:
    """Dispatch a ``dps projects`` subcommand, bridging async to sync.

    The single ``asyncio.run`` in the CLI. Everything below the repository port is async
    (ADR-0012); this is where that stops being the caller's problem.
    """
    if repository is None:
        resolved = _repository_for(args)
        if resolved is None:
            return 1
        repository = resolved

    try:
        return asyncio.run(_dispatch_projects(args, repository))
    except ProjectNotFoundError as exc:
        print(f"dps: {exc}", file=sys.stderr)
        return 1
    except DpsError as exc:
        print(f"dps: {exc}", file=sys.stderr)
        return 1


def _repository_for(args: argparse.Namespace) -> ProjectRepository | None:
    """Build the real repository, or explain why it cannot be built.

    Returns ``None`` after printing the reason, rather than raising: a missing database URL is a
    configuration mistake with an obvious remedy, not an internal error worth a traceback.
    """
    url = args.database_url or database_url()
    if not url:
        print(
            "dps: no project store configured. Set $DPS_DATABASE_URL or pass --database-url, "
            "e.g. postgresql+asyncpg://localhost/dps. There is deliberately no default: "
            "writing to a local database when you meant another one is worse than refusing.",
            file=sys.stderr,
        )
        return None
    try:
        return SqlAlchemyProjectRepository(create_engine(url))
    except ValueError as exc:
        print(f"dps: {exc}", file=sys.stderr)
        return None


async def _dispatch_projects(args: argparse.Namespace, repository: ProjectRepository) -> int:
    if args.projects_command == "save":
        return await _projects_save(args, repository)
    if args.projects_command == "list":
        return await _projects_list(repository)
    if args.projects_command == "versions":
        return await _projects_versions(args, repository)
    if args.projects_command == "load":
        return await _projects_load(args, repository)
    return await _projects_delete(args, repository)


async def _projects_save(args: argparse.Namespace, repository: ProjectRepository) -> int:
    """Store a project file as a new version.

    Not gated on validation, unlike ``dps generate``. Saving work in progress is legitimate - an
    architecture mid-design is exactly what someone wants to come back to - whereas generating
    from a broken project produces broken output.

    ``--expect-version`` turns the save into a compare-and-swap (ADR-0016). The resulting
    ``VersionConflictError`` is a ``DpsError``, so ``_run_projects`` already prints it and exits 1
    - and the message it prints names the version to load.
    """
    path = Path(args.project)
    if not path.is_file():
        print(f"dps: no project file at {path}.", file=sys.stderr)
        if args.project == DEFAULT_PROJECT_FILE:
            print(
                f"dps: pass a path, or create {DEFAULT_PROJECT_FILE} in this directory.",
                file=sys.stderr,
            )
        return 1

    try:
        project = load_project(path)
    except (DpsError, ValueError) as exc:
        print(f"dps: could not read {path}:\n{exc}", file=sys.stderr)
        return 1

    info = await repository.save(project, expected_version_number=args.expect_version)
    print(f"saved {info.name!r} as version {info.version_number} ({info.version})")
    return 0


async def _projects_list(repository: ProjectRepository) -> int:
    projects = await repository.list_projects()
    if not projects:
        print("No projects stored.")
        return 0

    width = max(len(summary.name) for summary in projects)
    for summary in projects:
        plural = "version" if summary.version_count == 1 else "versions"
        count = f"{summary.version_count} {plural}"
        print(
            f"{summary.name:<{width}}  {count:<12}  latest {summary.latest_version}"
            f"  {_stamp(summary.last_modified)}"
        )
    return 0


async def _projects_versions(args: argparse.Namespace, repository: ProjectRepository) -> int:
    """List every version, newest first.

    Both numbers are shown side by side because they are different facts and the author's string
    is the ambiguous one - seeing them together is what makes ``--version-number`` discoverable.
    """
    versions = await repository.list_versions(args.name)
    print(args.name)
    width = max(len(info.version) for info in versions)
    for info in versions:
        print(f"  {info.version_number:>3}  {info.version:<{width}}  {_stamp(info.created_at)}")
    return 0


async def _projects_load(args: argparse.Namespace, repository: ProjectRepository) -> int:
    if args.version_number is not None:
        project = await repository.load_version(args.name, args.version_number)
    else:
        project = await repository.load(args.name, args.version)

    content = dump_project(project)
    if args.output is None:
        print(content, end="")
        return 0

    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    print(f"wrote {destination}")
    return 0


async def _projects_delete(args: argparse.Namespace, repository: ProjectRepository) -> int:
    """Delete a project and every version of it.

    ``--yes`` is required rather than prompting: a prompt is unusable in the CI and scripting
    cases this command exists for, and there is no soft delete to undo a mistake with.
    """
    if not args.yes:
        versions = await repository.list_versions(args.name)
        plural = "version" if len(versions) == 1 else "versions"
        print(
            f"dps: refusing to delete {args.name!r} without --yes. It has {len(versions)} "
            f"{plural} and there is no undo: delete removes the project and its entire history.",
            file=sys.stderr,
        )
        return 1

    await repository.delete(args.name)
    print(f"deleted {args.name!r} and every version of it")
    return 0


def _stamp(moment: datetime) -> str:
    """Render a timestamp as UTC, to the second.

    Explicitly converted rather than assumed: the store guarantees aware datetimes, and printing
    a local-time string from one would be a quiet lie about what is recorded.
    """
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- #
# serve                                                                        #
# --------------------------------------------------------------------------- #


def _run_serve(
    args: argparse.Namespace,
    registry: Registry | None,
    repository: ProjectRepository | None,
) -> int:
    """Run the HTTP API.

    The store is resolved here rather than left to the app factory so that a missing database URL
    is a startup error with an obvious remedy, instead of a server that accepts connections and
    answers 503 to every persistence request.

    ``--reload`` cannot serve an app object - uvicorn's reloader re-imports by name in a fresh
    process, so a constructed app would be discarded. It is passed the import string instead,
    which means the injected registry and repository do not apply and discovery runs again in the
    child. That is stated rather than silently ignored.
    """
    frontend = args.frontend or os.environ.get(FRONTEND_DIR_ENV) or None
    if frontend is not None and args.reload:
        print(
            "dps: --reload cannot be combined with --frontend. --reload is for development, and in "
            "development the Wizard is served by `pnpm dev` with hot reload; a built bundle would "
            f"be stale. Drop one of them (unset ${FRONTEND_DIR_ENV} if it came from there).",
            file=sys.stderr,
        )
        return 2

    if repository is None:
        resolved = _repository_for(args)
        if resolved is None:
            return 1
        repository = resolved

    import uvicorn  # noqa: PLC0415

    from dps.api import create_app  # noqa: PLC0415
    from dps.api.frontend import FrontendNotBuiltError  # noqa: PLC0415

    if args.reload:
        print(
            "dps: --reload re-imports the app in a fresh process, so plugin discovery runs there "
            "and any injected store is not used.",
            file=sys.stderr,
        )
        uvicorn.run("dps.api:create_app", factory=True, host=args.host, port=args.port, reload=True)
        return 0

    try:
        app = create_app(
            repository=repository,
            registry=registry,
            frontend_dir=None if frontend is None else Path(frontend),
        )
    except FrontendNotBuiltError as exc:
        print(f"dps: {exc}", file=sys.stderr)
        return 1
    print(f"dps: serving on http://{args.host}:{args.port}")
    if frontend is not None:
        print(f"dps: the Wizard is at http://{args.host}:{args.port}/")
    print(f"dps: interactive docs at http://{args.host}:{args.port}/docs")
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            f"dps: warning - bound to {args.host}, and nothing in this API is authenticated. "
            f"Anyone who can reach this port can read, overwrite and delete every project.",
            file=sys.stderr,
        )
    uvicorn.run(app, host=args.host, port=args.port)
    return 0
