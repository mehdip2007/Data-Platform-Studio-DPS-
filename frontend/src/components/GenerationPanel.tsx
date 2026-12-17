/**
 * Generate: turn a validated draft into artifacts, and preview them.
 *
 * Shared by the Wizard's Review step and the Canvas side panel (ADR-0020), so
 * the generation gate (ADR-0011) is enforced in one place: Generate is disabled
 * while the project has errors, because artifacts built from a broken
 * architecture would be worse than none.
 *
 * Two exports, because the two views lay the parts out differently:
 * `GenerationPanel` is the whole thing (the Canvas), and `GenerateButton` /
 * `GenerationResults` are its action and its results (the Review step).
 */

import { useProjectStore } from "../state/projectStore";
import { useValidationStore } from "../state/validationStore";
import { useGenerationStore } from "../state/generationStore";
import { ArtifactPreview } from "./ArtifactPreview";

export function GenerateButton() {
  const report = useValidationStore((s) => s.report);
  const generating = useGenerationStore((s) => s.loading);
  const generate = useGenerationStore((s) => s.generate);
  const named = useProjectStore((s) => s.project.name.trim() !== "");
  const hasErrors = report !== null && !report.valid;

  return (
    <button
      type="button"
      onClick={() => void generate(useProjectStore.getState().project)}
      disabled={generating || !named || hasErrors}
      title={
        hasErrors
          ? "Generation is blocked while the project has errors — broken output is worse than no output."
          : undefined
      }
    >
      {generating ? "Generating…" : "Generate"}
    </button>
  );
}

export function GenerationResults() {
  const report = useValidationStore((s) => s.report);
  const artifacts = useGenerationStore((s) => s.artifacts);
  const problems = useGenerationStore((s) => s.problems);
  const refusal = useGenerationStore((s) => s.refusal);
  const error = useGenerationStore((s) => s.error);
  const hasErrors = report !== null && !report.valid;

  return (
    <>
      {hasErrors ? (
        <p className="step__gate">
          Generate is disabled while there are errors. Generation is gated on validation — artifacts
          built from a broken architecture would be worse than none.
        </p>
      ) : null}

      {error ? (
        <div className="validation-error" role="alert">
          <strong>Could not generate:</strong> {error.message}
        </div>
      ) : null}

      <ArtifactPreview artifacts={artifacts} problems={problems} refusal={refusal} />
    </>
  );
}

export function GenerationPanel() {
  return (
    <section className="generation" aria-label="Generate">
      <GenerateButton />
      <GenerationResults />
    </section>
  );
}
