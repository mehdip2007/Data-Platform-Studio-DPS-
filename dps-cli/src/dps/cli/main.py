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

The interface is deliberately stdlib-only (``argparse``) to keep the dependency surface minimal.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from dps.core.errors import DpsError
from dps.core.issues import Severity
from dps.core.serialization import load_project, save_project
from dps.generation import Generator
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import EntryPointSource, FilesystemSource, PluginSource
from dps.recommendation import Recommender
from dps.validation import Validator

if TYPE_CHECKING:
    from collections.abc import Sequence

    from dps.core.model import Project
    from dps.generation import GenerationReport
    from dps.recommendation import RecommendationReport
    from dps.validation import ValidationReport

__all__ = ["main"]

#: What ``dps validate`` reads when given no path. The name the codec writes by default.
DEFAULT_PROJECT_FILE = "dps.project.yaml"


def main(argv: Sequence[str] | None = None, registry: Registry | None = None) -> int:
    """Entry point for the ``dps`` command.

    Args:
        argv: Command-line arguments, excluding the program name. ``None`` means ``sys.argv[1:]``.
        registry: An explicit registry, bypassing discovery configuration. The injection seam that
            lets the CLI be tested without depending on what happens to be installed on the
            machine running the tests.

    Returns:
        A process exit code.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "plugins":
        return _run_plugins(args, registry)
    if args.command == "validate":
        return _run_validate(args, registry)
    if args.command == "recommend":
        return _run_recommend(args, registry)
    if args.command == "generate":
        return _run_generate(args, registry)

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

    return parser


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


def _print_generation_problems(report: GenerationReport) -> None:
    """Print generation problems to stderr, one per line, naming the component."""
    for problem in report.problems:
        where = f"[{problem.component_id}] " if problem.component_id else ""
        print(f"dps: {where}{problem.message}", file=sys.stderr)
