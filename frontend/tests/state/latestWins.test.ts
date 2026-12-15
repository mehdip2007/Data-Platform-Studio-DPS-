/**
 * Latest request wins, in every store that answers a question about the draft.
 *
 * Validate-on-edit makes overlapping requests ordinary. A response that arrives
 * after a newer request was sent - or after the store was cleared because the
 * draft changed - must never be written.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { useValidationStore } from "../../src/state/validationStore";
import { useRecommendationStore } from "../../src/state/recommendationStore";
import { useGenerationStore } from "../../src/state/generationStore";
import type { ProjectDocument } from "../../src/api/model";

const DRAFT = { schema_version: 1, name: "analytics", components: [] } as unknown as ProjectDocument;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** fetch that answers only when told to, in whatever order the test chooses. */
function deferredFetch() {
  const pending: ((response: Response) => void)[] = [];
  const failures: ((error: Error) => void)[] = [];
  globalThis.fetch = vi.fn(
    () =>
      new Promise<Response>((resolve, reject) => {
        pending.push(resolve);
        failures.push(reject);
      }),
  ) as unknown as typeof fetch;
  return { pending, failures };
}

const report = (summary: string) => ({ project: "analytics", valid: true, summary, issues: [] });

beforeEach(() => {
  vi.restoreAllMocks();
  useValidationStore.getState().clear();
  useRecommendationStore.getState().clear();
  useGenerationStore.getState().clear();
});

describe("validationStore", () => {
  it("drops an older response that arrives after a newer one", async () => {
    const { pending } = deferredFetch();
    const first = useValidationStore.getState().validate({ n: 1 });
    const second = useValidationStore.getState().validate({ n: 2 });

    pending[1](json(report("newer")));
    await second;
    pending[0](json(report("older")));
    await first;

    expect(useValidationStore.getState().report?.summary).toBe("newer");
    expect(useValidationStore.getState().loading).toBe(false);
  });

  it("drops an older failure too", async () => {
    const { pending, failures } = deferredFetch();
    const first = useValidationStore.getState().validate({ n: 1 });
    const second = useValidationStore.getState().validate({ n: 2 });

    pending[1](json(report("newer")));
    await second;
    failures[0](new TypeError("Failed to fetch"));
    await first;

    expect(useValidationStore.getState().error).toBeNull();
  });

  it("drops a response that arrives after a clear", async () => {
    const { pending } = deferredFetch();
    const request = useValidationStore.getState().validate({});
    useValidationStore.getState().clear();
    pending[0](json(report("too late")));
    await request;

    expect(useValidationStore.getState().report).toBeNull();
    expect(useValidationStore.getState().subject).toBeNull();
  });

  it("records which draft it is answering about", () => {
    deferredFetch();
    const draft = { n: 1 };
    void useValidationStore.getState().validate(draft);
    expect(useValidationStore.getState().subject).toBe(draft);
  });
});

describe("recommendationStore", () => {
  it("drops suggestions that arrive after the draft changed", async () => {
    const { pending, failures } = deferredFetch();
    const request = useRecommendationStore.getState().fetch(DRAFT);
    expect(useRecommendationStore.getState().subject).toBe(DRAFT);
    useRecommendationStore.getState().clear();
    pending[0](
      json({
        project: "analytics",
        summary: "1 suggestion",
        suggestions: [{ id: "x", rule: "r", summary: "s", components: [] }],
        rejected: [],
      }),
    );
    await request;

    expect(useRecommendationStore.getState().suggestions).toEqual([]);
    expect(useRecommendationStore.getState().loading).toBe(false);

    const failing = useRecommendationStore.getState().fetch(DRAFT);
    useRecommendationStore.getState().clear();
    failures[1](new TypeError("Failed to fetch"));
    await failing;
    expect(useRecommendationStore.getState().error).toBeNull();
  });
});

describe("generationStore", () => {
  it("drops artifacts that arrive after the draft changed", async () => {
    const { pending, failures } = deferredFetch();
    const request = useGenerationStore.getState().generate(DRAFT);
    expect(useGenerationStore.getState().subject).toBe(DRAFT);
    useGenerationStore.getState().clear();
    pending[0](json({ project: "analytics", artifacts: { "a.yml": "x" }, problems: [] }));
    await request;

    expect(useGenerationStore.getState().artifacts).toEqual({});
    expect(useGenerationStore.getState().loading).toBe(false);

    const failing = useGenerationStore.getState().generate(DRAFT);
    useGenerationStore.getState().clear();
    failures[1](new TypeError("Failed to fetch"));
    await failing;
    expect(useGenerationStore.getState().error).toBeNull();
  });
});
