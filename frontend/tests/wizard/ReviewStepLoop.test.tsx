/**
 * The increment-2 loop, end to end through the UI:
 * validate -> suggest -> accept -> the draft is replaced and re-validated.
 *
 * Routed by URL rather than by call order, so the test does not depend on how
 * many requests the component makes or in what sequence.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ReviewStep } from "../../src/wizard/steps/ReviewStep";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { useRecommendationStore } from "../../src/state/recommendationStore";
import { useGenerationStore } from "../../src/state/generationStore";
import { usePersistenceStore } from "../../src/state/persistenceStore";

const SUGGESTION = {
  id: "recommend.connect-warehouse-source:models:writes-to:warehouse",
  rule: "recommend.connect-warehouse-source",
  summary: "Connect 'models' to 'warehouse' (writes-to).",
  components: ["models", "warehouse"],
};

const ISSUE = {
  rule: "deps.warehouse-without-source",
  severity: "warning",
  message: "'warehouse' has no source of data",
  remedy: "Connect it to something.",
  components: ["warehouse"],
  path: "",
};

/** The document the server would return from apply — note the new connection. */
const DERIVED = {
  schema_version: 1,
  name: "analytics",
  version: "0.1.0",
  components: [],
  connections: [{ source: "models", target: "warehouse", role: "writes-to" }],
  environments: [],
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** Route by URL, and record what was asked for. */
function routeFetch(overrides: Record<string, () => Response> = {}) {
  const seen: string[] = [];
  const handlers: Record<string, () => Response> = {
    "/v1/validate": () => json({ project: "analytics", valid: true, summary: "1 warning", issues: [ISSUE] }),
    "/v1/recommend": () =>
      json({ project: "analytics", summary: "1 suggestion", suggestions: [SUGGESTION], rejected: [] }),
    "/v1/recommend/apply": () => json({ project: DERIVED }),
    ...overrides,
  };
  const mock = vi.fn((url: string) => {
    seen.push(url);
    const handler = handlers[url];
    if (!handler) return Promise.resolve(json({ error: "not_found", message: url, detail: {} }, 404));
    return Promise.resolve(handler());
  });
  globalThis.fetch = mock as unknown as typeof fetch;
  return { seen };
}

function renderStep() {
  render(
    <MemoryRouter>
      <ReviewStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
  useProjectStore.getState().setMeta({ name: "analytics" });
  useValidationStore.getState().clear();
  useRecommendationStore.getState().clear();
  useGenerationStore.getState().clear();
  usePersistenceStore.getState().clear();
  vi.restoreAllMocks();
});

describe("the accept loop", () => {
  it("accepting replaces the draft with the server's derived document", async () => {
    routeFetch();
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await screen.findByText(SUGGESTION.summary);

    await userEvent.click(screen.getByRole("button", { name: /Accept:/ }));

    // The connection came from the API. The browser computed nothing (ADR-0015).
    await waitFor(() =>
      expect(useProjectStore.getState().project.connections).toEqual(DERIVED.connections),
    );
  });

  it("re-validates after accepting, so the user watches the issue resolve", async () => {
    const { seen } = routeFetch();
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await screen.findByText(SUGGESTION.summary);
    await userEvent.click(screen.getByRole("button", { name: /Accept:/ }));

    await waitFor(() => expect(seen).toContain("/v1/recommend/apply"));
    // Apply, then validate: the point of the loop is seeing the issue disappear.
    await waitFor(() =>
      expect(seen.indexOf("/v1/validate")).toBeGreaterThan(seen.indexOf("/v1/recommend/apply")),
    );
  });

  it("a stale suggestion refreshes the list instead of raising an error", async () => {
    routeFetch({
      "/v1/recommend/apply": () =>
        json(
          {
            error: "unknown_suggestion",
            message: "No suggestion ... for this project.",
            detail: { suggestion_id: SUGGESTION.id, available: [] },
          },
          404,
        ),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await screen.findByText(SUGGESTION.summary);
    await userEvent.click(screen.getByRole("button", { name: /Accept:/ }));

    expect(await screen.findByText(/no longer applies/i)).toBeInTheDocument();
    expect(screen.queryByText(/Could not fetch suggestions/)).not.toBeInTheDocument();
    // The draft is untouched — nothing was applied.
    expect(useProjectStore.getState().project.connections ?? []).toEqual([]);
  });
});

describe("the generation gate", () => {
  it("Generate is disabled while the project has errors, and says why", async () => {
    routeFetch({
      "/v1/validate": () =>
        json({
          project: "analytics",
          valid: false,
          summary: "1 error",
          issues: [{ ...ISSUE, severity: "error" }],
        }),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Validate" }));
    await screen.findByText(/Issues found/);

    expect(screen.getByRole("button", { name: "Generate" })).toBeDisabled();
    expect(screen.getByText(/Generation is gated on validation/i)).toBeInTheDocument();
  });

  it("Generate renders artifacts when the project is clean", async () => {
    routeFetch({
      "/v1/generate": () =>
        json({
          project: "analytics",
          artifacts: { "docker-compose.yml": "services:\n  warehouse: {}\n" },
          problems: [],
        }),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Generate" }));

    expect(await screen.findByLabelText("Generated docker-compose.yml")).toBeInTheDocument();
  });
});

describe("saving", () => {
  it("confirms with both version numbers", async () => {
    routeFetch({
      "/v1/projects": () =>
        json(
          {
            name: "analytics",
            version: "0.1.0",
            version_number: 4,
            schema_version: 1,
            created_at: "2026-08-11T09:14:22Z",
          },
          201,
        ),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Save version" }));

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("#4");
    expect(status).toHaveTextContent("0.1.0");
  });

  it("reports an unreachable store rather than failing silently", async () => {
    routeFetch({
      "/v1/projects": () =>
        json(
          { error: "database_unavailable", message: "The project store cannot be reached", detail: {} },
          503,
        ),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Save version" }));

    expect(await screen.findByText(/Store unavailable/)).toBeInTheDocument();
  });
});

describe("actions need a project name", () => {
  it("every action is disabled until the project is named", () => {
    useProjectStore.getState().setMeta({ name: "" });
    routeFetch();
    renderStep();

    for (const name of ["Validate", "Suggest fixes", "Generate", "Save version"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
  });
});

describe("a save conflict", () => {
  it("explains what happened and offers the newer version", async () => {
    routeFetch({
      "/v1/projects": () =>
        json(
          {
            error: "version_conflict",
            message:
              "Project 'analytics' is at version 9, not the version 3 this save expected. " +
              "Someone else saved while you were editing.",
            detail: { name: "analytics", expected: 3, actual: 9 },
          },
          409,
        ),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Save version" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Not saved/);
    expect(alert).toHaveTextContent(/version #9/);
    expect(alert).toHaveTextContent(/Someone else saved/);
    // And it says the draft is safe, because the user's first fear is that it is not.
    expect(alert).toHaveTextContent(/Nothing was lost/);
    expect(screen.getByRole("button", { name: /Load version #9/ })).toBeInTheDocument();
  });

  it("loading the newer version replaces the draft and clears the conflict", async () => {
    const conflicted = {
      error: "version_conflict",
      message: "conflict",
      detail: { name: "analytics", expected: 3, actual: 9 },
    };
    const { seen } = routeFetch({
      "/v1/projects": () => json(conflicted, 409),
      "/v1/projects/analytics/versions/9": () =>
        new Response(JSON.stringify({ project: DERIVED }), {
          status: 200,
          headers: { "content-type": "application/json", ETag: '"9"' },
        }),
    });
    renderStep();

    await userEvent.click(screen.getByRole("button", { name: "Save version" }));
    await userEvent.click(await screen.findByRole("button", { name: /Load version #9/ }));

    await waitFor(() => expect(seen).toContain("/v1/projects/analytics/versions/9"));
    await waitFor(() =>
      expect(useProjectStore.getState().project.connections).toEqual(DERIVED.connections),
    );
    expect(screen.queryByText(/Not saved/)).not.toBeInTheDocument();
  });
});
