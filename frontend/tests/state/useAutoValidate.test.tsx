import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useAutoValidate, AUTO_VALIDATE_DELAY_MS } from "../../src/state/useAutoValidate";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { useRecommendationStore } from "../../src/state/recommendationStore";
import { useGenerationStore } from "../../src/state/generationStore";

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

let calls: { url: string; body: unknown }[] = [];

beforeEach(() => {
  vi.useFakeTimers();
  calls = [];
  globalThis.fetch = vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url, body: init?.body ? JSON.parse(init.body as string) : null });
    if (url === "/v1/recommend") {
      return Promise.resolve(json({ project: "a", summary: "", suggestions: [], rejected: [] }));
    }
    return Promise.resolve(json({ project: "a", valid: true, summary: "no issues", issues: [] }));
  }) as unknown as typeof fetch;
  useProjectStore.getState().reset();
  useValidationStore.getState().clear();
  useRecommendationStore.getState().clear();
  useGenerationStore.getState().clear();
});

afterEach(() => {
  vi.useRealTimers();
});

function namedDraftWithComponent() {
  act(() => {
    useProjectStore.getState().setMeta({ name: "analytics" });
    useProjectStore.getState().addComponent();
  });
}

const validations = () => calls.filter((c) => c.url === "/v1/validate");

describe("useAutoValidate", () => {
  it("validates after the draft has been still for the delay", async () => {
    renderHook(() => useAutoValidate());
    namedDraftWithComponent();

    await act(async () => {
      vi.advanceTimersByTime(AUTO_VALIDATE_DELAY_MS - 1);
    });
    expect(validations()).toHaveLength(0);

    await act(async () => {
      vi.advanceTimersByTime(1);
    });
    expect(validations()).toHaveLength(1);
    expect((validations()[0].body as { project: { name: string } }).project.name).toBe("analytics");
  });

  it("debounces: a burst of edits is one request, about the last draft", async () => {
    renderHook(() => useAutoValidate());
    namedDraftWithComponent();
    for (const name of ["a", "an", "ana"]) {
      act(() => useProjectStore.getState().setMeta({ name }));
      await act(async () => {
        vi.advanceTimersByTime(100);
      });
    }
    await act(async () => {
      vi.advanceTimersByTime(AUTO_VALIDATE_DELAY_MS);
    });
    expect(validations()).toHaveLength(1);
    expect((validations()[0].body as { project: { name: string } }).project.name).toBe("ana");
  });

  it("sends nothing for a draft with no name or no components", async () => {
    renderHook(() => useAutoValidate());
    act(() => useProjectStore.getState().setMeta({ name: "analytics" }));
    await act(async () => {
      vi.advanceTimersByTime(AUTO_VALIDATE_DELAY_MS * 2);
    });
    act(() => {
      useProjectStore.getState().setMeta({ name: " " });
      useProjectStore.getState().addComponent();
    });
    await act(async () => {
      vi.advanceTimersByTime(AUTO_VALIDATE_DELAY_MS * 2);
    });
    expect(validations()).toHaveLength(0);
  });

  it("does not re-ask about a draft already validated", async () => {
    renderHook(() => useAutoValidate());
    namedDraftWithComponent();
    await act(async () => {
      await useValidationStore.getState().validate(useProjectStore.getState().project);
    });
    await act(async () => {
      vi.advanceTimersByTime(AUTO_VALIDATE_DELAY_MS * 2);
    });
    expect(validations()).toHaveLength(1);
  });

  it("clears suggestions and artifacts that describe an older draft", async () => {
    renderHook(() => useAutoValidate());
    namedDraftWithComponent();
    const before = useProjectStore.getState().project;
    await act(async () => {
      await useRecommendationStore.getState().fetch(before);
    });
    act(() => {
      useGenerationStore.setState({ artifacts: { "docker-compose.yml": "x" }, subject: before });
    });
    expect(useRecommendationStore.getState().subject).toBe(before);

    act(() => useProjectStore.getState().setMeta({ name: "renamed" }));

    expect(useRecommendationStore.getState().subject).toBeNull();
    expect(useGenerationStore.getState().artifacts).toEqual({});
  });

  it("keeps suggestions that describe the current draft", async () => {
    renderHook(() => useAutoValidate());
    namedDraftWithComponent();
    const current = useProjectStore.getState().project;
    await act(async () => {
      await useRecommendationStore.getState().fetch(current);
    });
    // A re-render with the same draft must not clear them.
    act(() => useProjectStore.setState({}));
    expect(useRecommendationStore.getState().subject).toBe(current);
  });
});
