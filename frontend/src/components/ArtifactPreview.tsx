/**
 * Generated artifacts, previewed and downloadable.
 *
 * The API returns artifacts in the response body as a path-to-content mapping.
 * Nothing is written to disk: the server has no output directory, and the
 * browser cannot write to a chosen one. To generate a tree onto disk, use
 * `dps generate -o DIR`.
 */

import type { GenerateResponse } from "../api/client";
import type { Refusal } from "../state/generationStore";

interface Props {
  artifacts: Record<string, string>;
  problems: GenerateResponse["problems"];
  refusal: Refusal | null;
}

export function ArtifactPreview({ artifacts, problems, refusal }: Props) {
  if (refusal) {
    return (
      <div className="artifacts__refusal" role="status">
        <strong>
          {refusal.kind === "validation_failed"
            ? "Nothing generated — the project has errors."
            : "Nothing generated — no plugin had a template."}
        </strong>
        <p>{refusal.message}</p>
      </div>
    );
  }

  const paths = Object.keys(artifacts).sort();
  if (paths.length === 0) return null;

  return (
    <div className="artifacts">
      {paths.map((path) => (
        <section key={path} className="artifact">
          <h4>
            {path}{" "}
            <a
              href={downloadHref(artifacts[path])}
              download={path.split("/").pop() ?? path}
            >
              Download
            </a>
          </h4>
          <pre aria-label={`Generated ${path}`}>{artifacts[path]}</pre>
        </section>
      ))}

      {problems.length > 0 ? (
        <details className="artifacts__problems">
          {/* A 200 can still carry problems: some components rendered, others did
              not. That is a partial success and is reported as one. */}
          <summary>{problems.length} component(s) did not render</summary>
          <ul>
            {problems.map((problem, index) => (
              <li key={`${problem.component_id ?? "project"}-${index}`}>
                <code>{problem.component_id ?? "(project)"}</code> — {problem.message}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

/** A data: URL so Download works without a server round trip. */
function downloadHref(content: string): string {
  return `data:text/plain;charset=utf-8,${encodeURIComponent(content)}`;
}
