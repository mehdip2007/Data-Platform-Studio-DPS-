import { describe, it, expect, vi, beforeEach } from "vitest";
import { useValidationStore } from "../../src/state/validationStore";

function mockValidateResponse(valid: boolean, issues: unknown[] = []) {
  globalThis.fetch = vi.fn(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          project: "test",
          valid,
          summary: `${issues.length} issue(s)`,
          issues,
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    ),
  ) as typeof fetch;
}

beforeEach(() => {
  vi.restoreAllMocks();
  useValidationStore.getState().clear();
});

describe("validationStore", () => {
  it("starts idle — no report, not loading, no error", () => {
    const state = useValidationStore.getState();
    expect(state.report).toBeNull();
    expect(state.loading).toBe(false);
    expect(state.error).toBeNull();
  });

  it("validate sets loading, then stores the report", async () => {
    mockValidateResponse(true);

    await useValidationStore.getState().validate({ name: "test" });

    const state = useValidationStore.getState();
    expect(state.loading).toBe(false);
    expect(state.report).not.toBeNull();
    expect(state.report!.valid).toBe(true);
    expect(state.error).toBeNull();
  });

  it("stores issues with coerced severity", async () => {
    mockValidateResponse(false, [
      {
        rule: "technology.unknown",
        severity: "error",
        message: "no plugin",
        remedy: "install it",
        components: ["warehouse"],
        path: "",
      },
    ]);

    await useValidationStore.getState().validate({});

    const state = useValidationStore.getState();
    expect(state.report!.valid).toBe(false);
    expect(state.report!.issues).toHaveLength(1);
    expect(state.report!.issues[0].severity).toBe("error");
  });

  it("stores an ApiError on a 422", async () => {
    globalThis.fetch = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: "invalid_document",
            message: "Not a project",
          }),
          { status: 422, headers: { "content-type": "application/json" } },
        ),
      ),
    ) as typeof fetch;

    await useValidationStore.getState().validate({});

    const state = useValidationStore.getState();
    expect(state.loading).toBe(false);
    expect(state.report).toBeNull();
    expect(state.error).not.toBeNull();
    expect(state.error!.name).toBe("ApiError");
  });

  it("stores a NetworkError when the server is unreachable", async () => {
    globalThis.fetch = vi.fn(() =>
      Promise.reject(new TypeError("Failed to fetch")),
    ) as typeof fetch;

    await useValidationStore.getState().validate({});

    const state = useValidationStore.getState();
    expect(state.error).not.toBeNull();
    expect(state.error!.name).toBe("NetworkError");
  });

  it("clear resets report and error", async () => {
    mockValidateResponse(true);
    await useValidationStore.getState().validate({});
    expect(useValidationStore.getState().report).not.toBeNull();

    useValidationStore.getState().clear();

    const state = useValidationStore.getState();
    expect(state.report).toBeNull();
    expect(state.error).toBeNull();
  });
});
