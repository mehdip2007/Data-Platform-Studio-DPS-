/**
 * Step 5: review — the assembled document, and the rest of the loop.
 *
 * Validate → read the issues → Fix (ask for suggestions) → Accept one → the
 * issue disappears. Then Generate, then Save.
 *
 * Accept is the step worth understanding: it posts the draft and a suggestion
 * id to the API and swaps the draft for the derived document that comes back.
 * The model change is computed in Python by `Suggestion.apply`, which re-runs
 * every invariant; computing it here would be a second definition of the model
 * that does not (ADR-0015).
 */

import { useProjectStore } from "../../state/projectStore";
import { useValidationStore } from "../../state/validationStore";
import { useRecommendationStore } from "../../state/recommendationStore";
import { useGenerationStore } from "../../state/generationStore";
import { usePersistenceStore } from "../../state/persistenceStore";
import { IssueList } from "../../components/IssueList";
import { SuggestionList } from "../../components/SuggestionList";
import { ArtifactPreview } from "../../components/ArtifactPreview";
import { VersionHistory } from "../../components/VersionHistory";
import type { ProjectDocument } from "../../api/model";

export function ReviewStep() {
  const project = useProjectStore((s) => s.project);
  const loadDocument = useProjectStore((s) => s.loadDocument);

  const validate = useValidationStore((s) => s.validate);
  const report = useValidationStore((s) => s.report);
  const loading = useValidationStore((s) => s.loading);
  const error = useValidationStore((s) => s.error);

  const suggestions = useRecommendationStore((s) => s.suggestions);
  const rejected = useRecommendationStore((s) => s.rejected);
  const recommendSummary = useRecommendationStore((s) => s.summary);
  const recommending = useRecommendationStore((s) => s.loading);
  const applying = useRecommendationStore((s) => s.applying);
  const staleId = useRecommendationStore((s) => s.staleId);
  const recommendError = useRecommendationStore((s) => s.error);
  const fetchSuggestions = useRecommendationStore((s) => s.fetch);
  const accept = useRecommendationStore((s) => s.accept);

  const artifacts = useGenerationStore((s) => s.artifacts);
  const problems = useGenerationStore((s) => s.problems);
  const generating = useGenerationStore((s) => s.loading);
  const refusal = useGenerationStore((s) => s.refusal);
  const generateError = useGenerationStore((s) => s.error);
  const generate = useGenerationStore((s) => s.generate);

  const projects = usePersistenceStore((s) => s.projects);
  const versions = usePersistenceStore((s) => s.versions);
  const selected = usePersistenceStore((s) => s.selected);
  const historyLoading = usePersistenceStore((s) => s.loading);
  const saving = usePersistenceStore((s) => s.saving);
  const lastSaved = usePersistenceStore((s) => s.lastSaved);
  const persistError = usePersistenceStore((s) => s.error);
  const conflict = usePersistenceStore((s) => s.conflict);
  const resolveConflict = usePersistenceStore((s) => s.resolveConflict);
  const save = usePersistenceStore((s) => s.save);
  const listProjects = usePersistenceStore((s) => s.listProjects);
  const openVersions = usePersistenceStore((s) => s.openVersions);
  const load = usePersistenceStore((s) => s.load);

  const named = project.name.trim() !== "";
  const hasErrors = report !== null && !report.valid;

  /** Apply a suggestion, then re-validate so the user sees the issue go. */
  const onAccept = async (suggestionId: string) => {
    let derived: ProjectDocument | null = null;
    await accept(project, suggestionId, (doc) => {
      derived = doc;
      loadDocument(doc);
    });
    if (derived !== null) {
      await validate(derived);
      await fetchSuggestions(derived);
    }
  };

  return (
    <div className="step">
      <h2>Review</h2>
      <p className="step__help">
        This is the project document DPS will receive. Validate it, accept any fixes it
        suggests, then generate the deployment artifacts or save a version.
      </p>

      <pre className="yaml-preview" aria-label="Project document preview">
        {toYamlPreview(project)}
      </pre>

      <div className="step__actions">
        <button type="button" onClick={() => validate(project)} disabled={loading || !named}>
          {loading ? "Validating…" : "Validate"}
        </button>
        <button
          type="button"
          onClick={() => fetchSuggestions(project)}
          disabled={recommending || !named}
        >
          {recommending ? "Looking for fixes…" : "Suggest fixes"}
        </button>
        <button
          type="button"
          onClick={() => generate(project)}
          disabled={generating || !named || hasErrors}
          title={
            hasErrors
              ? "Generation is blocked while the project has errors — broken output is worse than no output."
              : undefined
          }
        >
          {generating ? "Generating…" : "Generate"}
        </button>
        <button type="button" onClick={() => save(project)} disabled={saving || !named}>
          {saving ? "Saving…" : "Save version"}
        </button>
      </div>

      {hasErrors ? (
        <p className="step__gate">
          Generate is disabled while there are errors. Generation is gated on validation —
          artifacts built from a broken architecture would be worse than none.
        </p>
      ) : null}

      {error ? (
        <div className="validation-error" role="alert">
          <strong>Could not validate:</strong> {error.message}
        </div>
      ) : null}

      {report ? (
        <div className="validation-result">
          <h3>
            {report.valid ? "✓ Valid" : "✗ Issues found"} — {report.summary}
          </h3>
          <IssueList issues={report.issues} />
        </div>
      ) : null}

      {recommendError ? (
        <div className="validation-error" role="alert">
          <strong>Could not fetch suggestions:</strong> {recommendError.message}
        </div>
      ) : null}

      {recommendSummary || suggestions.length > 0 || staleId ? (
        <section aria-label="Suggested fixes">
          <h3>Suggested fixes</h3>
          <SuggestionList
            suggestions={suggestions}
            rejected={rejected}
            summary={recommendSummary}
            applying={applying}
            staleId={staleId}
            onAccept={(id) => void onAccept(id)}
          />
        </section>
      ) : null}

      {generateError ? (
        <div className="validation-error" role="alert">
          <strong>Could not generate:</strong> {generateError.message}
        </div>
      ) : null}

      <ArtifactPreview artifacts={artifacts} problems={problems} refusal={refusal} />

      {lastSaved ? (
        <p className="save-result" role="status">
          Saved <strong>{lastSaved.name}</strong> as version #{lastSaved.version_number} (
          {lastSaved.version}).
        </p>
      ) : null}

      {conflict ? (
        <div className="conflict" role="alert">
          <strong>
            Not saved — {conflict.name} is at version #{conflict.actual}, and you were editing #
            {conflict.expected}.
          </strong>
          <p>{conflict.message}</p>
          <p className="conflict__note">
            Nothing was lost: their version is stored, and so is your draft, here in this tab.
            Loading #{conflict.actual} replaces what is on screen, so copy anything you need first.
          </p>
          <button type="button" onClick={() => void resolveConflict(loadDocument)}>
            Load version #{conflict.actual}
          </button>
        </div>
      ) : null}

      {persistError ? (
        <div className="validation-error" role="alert">
          <strong>Store unavailable:</strong> {persistError.message}
        </div>
      ) : null}

      <section aria-label="Saved projects">
        <h3>Saved projects</h3>
        <button type="button" onClick={() => listProjects()} disabled={historyLoading}>
          {historyLoading ? "Loading…" : "Refresh list"}
        </button>
        <VersionHistory
          projects={projects}
          versions={versions}
          selected={selected}
          loading={historyLoading}
          onOpen={(name) => void openVersions(name)}
          onLoad={(name, versionNumber) => void load(name, versionNumber, loadDocument)}
        />
      </section>
    </div>
  );
}

/**
 * A minimal YAML preview — enough to show the user what their project looks like.
 * Not a full serializer; for the canonical output, the API's load/save round-trips
 * through the Python codec.
 */
function toYamlPreview(doc: unknown, indent = 0): string {
  if (doc === null || doc === undefined) return "";
  if (typeof doc === "string") return doc;
  if (typeof doc === "number") return String(doc);
  if (typeof doc === "boolean") return String(doc);
  if (Array.isArray(doc)) {
    if (doc.length === 0) return "[]";
    return doc
      .map((item) => {
        const inner = toYamlPreview(item, indent + 2);
        if (typeof item === "object" && item !== null && !Array.isArray(item)) {
          return `${" ".repeat(indent)}- ${inner.replace(/^${" ".repeat(indent + 2)}/, "")}`;
        }
        return `${" ".repeat(indent)}- ${inner}`;
      })
      .join("\n");
  }
  if (typeof doc === "object") {
    const entries = Object.entries(doc as Record<string, unknown>).filter(
      ([, v]) => v !== undefined && v !== null && v !== "",
    );
    if (entries.length === 0) return "{}";
    return entries
      .map(([key, value]) => {
        const prefix = `${" ".repeat(indent)}${key}:`;
        if (Array.isArray(value) && value.length > 0) {
          return `${prefix}\n${toYamlPreview(value, indent + 2)}`;
        }
        if (typeof value === "object" && value !== null) {
          const inner = toYamlPreview(value, indent + 2);
          if (inner === "{}" || inner === "[]") return `${prefix} ${inner}`;
          return `${prefix}\n${inner}`;
        }
        return `${prefix} ${toYamlPreview(value, indent + 2)}`;
      })
      .join("\n");
  }
  return String(doc);
}
