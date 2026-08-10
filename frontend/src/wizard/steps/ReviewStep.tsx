/**
 * Step 5: review — the assembled document as YAML, plus a Validate button.
 *
 * The Validate button POSTs the draft to /v1/validate and renders the issues
 * below. The issue rendering is wired in Phase 6 (IssueList).
 */

import { useProjectStore } from "../../state/projectStore";
import { useValidationStore } from "../../state/validationStore";
import { IssueList } from "../../components/IssueList";

export function ReviewStep() {
  const project = useProjectStore((s) => s.project);
  const validate = useValidationStore((s) => s.validate);
  const report = useValidationStore((s) => s.report);
  const loading = useValidationStore((s) => s.loading);
  const error = useValidationStore((s) => s.error);

  const yamlPreview = toYamlPreview(project);

  return (
    <div className="step">
      <h2>Review &amp; Validate</h2>
      <p className="step__help">
        This is the project document DPS will receive. Click Validate to check it against
        the compatibility rules. Every issue will explain what is wrong, why it matters,
        and what to do about it.
      </p>

      <pre className="yaml-preview" aria-label="Project document preview">
        {yamlPreview}
      </pre>

      <button
        type="button"
        onClick={() => validate(project)}
        disabled={loading || project.name.trim() === ""}
      >
        {loading ? "Validating…" : "Validate"}
      </button>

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
