/**
 * The accept loop, shared by the Wizard's Review step and the Canvas:
 * apply on the server → the draft is replaced → re-validate → re-suggest.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useAcceptSuggestion } from "../../src/state/useAcceptSuggestion";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { useRecommendationStore } from "../../src/state/recommendationStore";
import type { ProjectDocument } from "../../src/api/model";

const DRAFT = { schema_version: 1, name: "analytics", version: "0.1.0", components: [] };
const DERIVED = { ...DRAFT, components: [{ id: "db", technology: "", category: "storage" }] };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** Every request, in order: its path and its parsed JSON body (null for a GET). */
let calls: { url: string; body: Record<string, unknown> | null }[] = [];
const paths = () => calls.map((c) => c.url);

/** Answers `/v1/recommend/apply` with DERIVED; `/v1/validate` and `/v1/recommend` at will. */
function routeFetch(options: { stale?: boolean; recommendError?: boolean } = {}) {
  calls = [];
  globalThis.fetch = vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url, body: init?.body ? (JSON.parse(init.body as string) as Record<string, unknown>) : null });
    if (url === "/v1/recommend/apply") {
      return Promise.resolve(
        options.stale
          ? json({ error: "unknown_suggestion", message: "gone", detail: { available: [] } }, 404)
          : json({ project: DERIVED }),
      );
    }
    if (url === "/v1/validate") {
      return Promise.resolve(json({ project: "analytics", valid: true, summary: "ok", issues: [] }));
    }
    if (url === "/v1/recommend") {
      return Promise.resolve(
        options.recommendError
          ? json({ error: "boom", message: "no", detail: {} }, 500)
          : json({ project: "analytics", summary: "", suggestions: [], rejected: [] }),
      );
    }
    return Promise.resolve(json({ error: "not_found", message: url, detail: {} }, 404));
  }) as unknown as typeof fetch;
}

beforeEach(() => {
  useProjectStore.getState().reset();
  useProjectStore.getState().loadDocument({ ...DRAFT, components: [] });
  useValidationStore.getState().clear();
  useRecommendationStore.getState().clear();
});

describe("useAcceptSuggestion", () => {
  it("replaces the draft, then re-validates and re-suggests about the new draft", async () => {
    routeFetch();
    const { result } = renderHook(() => useAcceptSuggestion());

    let applied: boolean | undefined;
    await act(async () => {
      applied = await result.current("s1");
    });

    expect(applied).toBe(true);
    expect(paths()).toEqual(["/v1/recommend/apply", "/v1/validate", "/v1/recommend"]);
    expect(calls[0].body).toMatchObject({ suggestion_id: "s1" });
    expect(useProjectStore.getState().project.components[0].id).toBe("db");
    expect(useValidationStore.getState().report?.valid).toBe(true);
    expect(useValidationStore.getState().subject).toBe(useProjectStore.getState().project);
  });

  it("reports that nothing was applied when the suggestion had gone stale", async () => {
    routeFetch({ stale: true });
    const { result } = renderHook(() => useAcceptSuggestion());

    let applied: boolean | undefined;
    await act(async () => {
      applied = await result.current("s1");
    });

    expect(applied).toBe(false);
    expect(paths()).toEqual(["/v1/recommend/apply"]);
    expect(useProjectStore.getState().project.components).toHaveLength(0);
    expect(useRecommendationStore.getState().staleId).toBe("s1");
  });

  it("a failed re-suggest is reported by the recommendation store, not thrown", async () => {
    routeFetch({ recommendError: true });
    const { result } = renderHook(() => useAcceptSuggestion());

    let applied: boolean | undefined;
    await act(async () => {
      applied = await result.current("s1");
    });

    expect(applied).toBe(true);
    expect(useRecommendationStore.getState().error?.message).toBe("no");
  });

  it("asks about the current draft, not one captured when the hook rendered", async () => {
    routeFetch();
    const { result } = renderHook(() => useAcceptSuggestion());
    const edited: ProjectDocument = {
      ...DRAFT,
      components: [{ id: "lake", technology: "", category: "storage" }],
    };
    act(() => useProjectStore.getState().loadDocument(edited));

    await act(async () => {
      await result.current("s1");
    });

    expect((calls[0].body?.project as { components: { id: string }[] }).components[0].id).toBe(
      "lake",
    );
    // The re-validate and re-suggest are about the derived draft, not the edited one.
    expect((calls[1].body?.project as { components: { id: string }[] }).components[0].id).toBe(
      "db",
    );
  });
});
