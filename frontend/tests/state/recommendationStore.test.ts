import { describe, it, expect, vi, beforeEach } from "vitest";
import { useRecommendationStore } from "../../src/state/recommendationStore";
import type { ProjectDocument } from "../../src/api/model";

const DRAFT = { schema_version: 1, name: "analytics", components: [] } as unknown as ProjectDocument;

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function mockOnce(body: unknown, status = 200) {
  globalThis.fetch = vi.fn(() => Promise.resolve(jsonResponse(body, status))) as typeof fetch;
}

const A_SUGGESTION = {
  id: "recommend.connect-warehouse-source:models:writes-to:warehouse",
  rule: "recommend.connect-warehouse-source",
  summary: "Connect 'models' to 'warehouse' (writes-to).",
  components: ["models", "warehouse"],
};

beforeEach(() => {
  vi.restoreAllMocks();
  useRecommendationStore.getState().clear();
});

describe("recommendationStore.fetch", () => {
  it("starts empty", () => {
    const state = useRecommendationStore.getState();
    expect(state.suggestions).toEqual([]);
    expect(state.applying).toBeNull();
  });

  it("stores suggestions, rejections and the summary", async () => {
    mockOnce({
      project: "analytics",
      summary: "1 suggestion",
      suggestions: [A_SUGGESTION],
      rejected: [{ id: "x", reason: "would introduce graph.cycle" }],
    });

    await useRecommendationStore.getState().fetch(DRAFT);

    const state = useRecommendationStore.getState();
    expect(state.suggestions).toHaveLength(1);
    expect(state.rejected[0].reason).toContain("graph.cycle");
    expect(state.summary).toBe("1 suggestion");
    expect(state.loading).toBe(false);
  });

  it("records a network failure instead of throwing", async () => {
    globalThis.fetch = vi.fn(() => Promise.reject(new TypeError("down"))) as typeof fetch;

    await useRecommendationStore.getState().fetch(DRAFT);

    expect(useRecommendationStore.getState().error).not.toBeNull();
    expect(useRecommendationStore.getState().loading).toBe(false);
  });
});

describe("recommendationStore.accept", () => {
  it("hands the derived document to the caller rather than editing the draft", async () => {
    // The store must never compute the change itself: the derived project comes
    // from the API, which ran Suggestion.apply in Python (ADR-0015).
    const derived = { ...DRAFT, connections: [{ source: "models", target: "warehouse" }] };
    mockOnce({ project: derived });

    const applied: ProjectDocument[] = [];
    await useRecommendationStore
      .getState()
      .accept(DRAFT, A_SUGGESTION.id, (doc) => applied.push(doc));

    expect(applied).toHaveLength(1);
    expect(applied[0]).toEqual(derived);
  });

  it("sends the draft and the id in the body", async () => {
    // Typed with its parameters so the recorded call can be read back.
    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(jsonResponse({ project: DRAFT })),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await useRecommendationStore.getState().accept(DRAFT, A_SUGGESTION.id, () => {});

    const [url, init] = fetchMock.mock.calls[0];
    if (init === undefined) throw new Error("expected a request body");
    expect(url).toBe("/v1/recommend/apply");
    expect(JSON.parse(init.body as string)).toEqual({
      project: DRAFT,
      suggestion_id: A_SUGGESTION.id,
    });
  });

  it("clears the set after applying, because every id is now stale", async () => {
    mockOnce({
      project: "analytics",
      summary: "1 suggestion",
      suggestions: [A_SUGGESTION],
      rejected: [],
    });
    await useRecommendationStore.getState().fetch(DRAFT);
    expect(useRecommendationStore.getState().suggestions).toHaveLength(1);

    mockOnce({ project: DRAFT });
    await useRecommendationStore.getState().accept(DRAFT, A_SUGGESTION.id, () => {});

    // Ids are computed from the project, and the project just changed.
    expect(useRecommendationStore.getState().suggestions).toEqual([]);
  });

  it("treats a stale id as a refresh, not an error", async () => {
    mockOnce({
      project: "analytics",
      summary: "2 suggestions",
      suggestions: [A_SUGGESTION, { ...A_SUGGESTION, id: "still-valid" }],
      rejected: [],
    });
    await useRecommendationStore.getState().fetch(DRAFT);

    mockOnce(
      {
        error: "unknown_suggestion",
        message: "No suggestion ... for this project.",
        detail: { suggestion_id: A_SUGGESTION.id, available: ["still-valid"] },
      },
      404,
    );

    const applied: unknown[] = [];
    await useRecommendationStore
      .getState()
      .accept(DRAFT, A_SUGGESTION.id, (doc) => applied.push(doc));

    const state = useRecommendationStore.getState();
    expect(applied).toEqual([]); // nothing was applied
    expect(state.error).toBeNull(); // and it is NOT surfaced as an error
    expect(state.staleId).toBe(A_SUGGESTION.id);
    expect(state.suggestions.map((s) => s.id)).toEqual(["still-valid"]);
    expect(state.applying).toBeNull();
  });

  it("still reports a genuine failure as an error", async () => {
    mockOnce({ error: "invalid_document", message: "not a project", detail: {} }, 422);

    await useRecommendationStore.getState().accept(DRAFT, A_SUGGESTION.id, () => {});

    const state = useRecommendationStore.getState();
    expect(state.error).not.toBeNull();
    expect(state.staleId).toBeNull();
  });
});
