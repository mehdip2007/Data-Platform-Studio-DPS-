import { describe, it, expect, vi, beforeEach } from "vitest";
import { useGenerationStore } from "../../src/state/generationStore";
import type { ProjectDocument } from "../../src/api/model";

const DRAFT = { schema_version: 1, name: "analytics", components: [] } as unknown as ProjectDocument;

function mockOnce(body: unknown, status = 200) {
  globalThis.fetch = vi.fn(() =>
    Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "content-type": "application/json" },
      }),
    ),
  ) as typeof fetch;
}

beforeEach(() => {
  vi.restoreAllMocks();
  useGenerationStore.getState().clear();
});

describe("generationStore", () => {
  it("stores artifacts on success", async () => {
    mockOnce({
      project: "analytics",
      artifacts: { "docker-compose.yml": "services:\n  warehouse: {}\n" },
      problems: [],
    });

    await useGenerationStore.getState().generate(DRAFT);

    const state = useGenerationStore.getState();
    expect(Object.keys(state.artifacts)).toEqual(["docker-compose.yml"]);
    expect(state.refusal).toBeNull();
    expect(state.loading).toBe(false);
  });

  it("keeps problems from a partial success", async () => {
    // A 200 can still carry problems: some components rendered, others did not.
    mockOnce({
      project: "analytics",
      artifacts: { "docker-compose.yml": "services: {}" },
      problems: [{ component_id: "odd", message: "no template" }],
    });

    await useGenerationStore.getState().generate(DRAFT);

    expect(useGenerationStore.getState().problems).toHaveLength(1);
    expect(useGenerationStore.getState().artifacts).not.toEqual({});
  });

  it("distinguishes a broken project from a missing template", async () => {
    // Same status, different fixes — which is exactly why the codes exist.
    mockOnce(
      { error: "validation_failed", message: "Cannot generate ... errors.", detail: {} },
      422,
    );
    await useGenerationStore.getState().generate(DRAFT);
    expect(useGenerationStore.getState().refusal?.kind).toBe("validation_failed");

    useGenerationStore.getState().clear();

    mockOnce(
      { error: "nothing_generated", message: "no plugin had a template", detail: {} },
      422,
    );
    await useGenerationStore.getState().generate(DRAFT);
    expect(useGenerationStore.getState().refusal?.kind).toBe("nothing_generated");
  });

  it("a refusal is not an error, and clears stale artifacts", async () => {
    mockOnce({ project: "analytics", artifacts: { "a.yml": "x" }, problems: [] });
    await useGenerationStore.getState().generate(DRAFT);
    expect(useGenerationStore.getState().artifacts).not.toEqual({});

    mockOnce({ error: "validation_failed", message: "nope", detail: {} }, 422);
    await useGenerationStore.getState().generate(DRAFT);

    const state = useGenerationStore.getState();
    expect(state.error).toBeNull();
    expect(state.artifacts).toEqual({});
  });

  it("an unexpected failure is an error, not a refusal", async () => {
    mockOnce({ error: "internal_error", message: "boom", detail: {} }, 500);

    await useGenerationStore.getState().generate(DRAFT);

    expect(useGenerationStore.getState().error).not.toBeNull();
    expect(useGenerationStore.getState().refusal).toBeNull();
  });
});
