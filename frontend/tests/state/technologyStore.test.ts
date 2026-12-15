import { describe, it, expect, beforeEach, vi } from "vitest";
import { useTechnologyStore } from "../../src/state/technologyStore";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  vi.restoreAllMocks();
  useTechnologyStore.getState().reset();
});

describe("technologyStore", () => {
  it("fetches the installed list once, however many callers ask", async () => {
    const fetchMock = vi.fn((_url: string) =>
      Promise.resolve(json({ technologies: [{ technology: "postgres" }] })),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await Promise.all([
      useTechnologyStore.getState().fetchAll(),
      useTechnologyStore.getState().fetchAll(),
    ]);
    await useTechnologyStore.getState().fetchAll();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(useTechnologyStore.getState().installed).toEqual([{ technology: "postgres" }]);
  });

  it("a failed listing is reported and can be retried", async () => {
    globalThis.fetch = vi.fn(() => Promise.reject(new TypeError("down"))) as unknown as typeof fetch;
    await useTechnologyStore.getState().fetchAll();
    expect(useTechnologyStore.getState().listError?.name).toBe("NetworkError");

    globalThis.fetch = vi.fn(() =>
      Promise.resolve(json({ technologies: [] })),
    ) as unknown as typeof fetch;
    await useTechnologyStore.getState().fetchAll();
    expect(useTechnologyStore.getState().installed).toEqual([]);
    expect(useTechnologyStore.getState().listError).toBeNull();
  });

  it("caches a schema per technology", async () => {
    const detail = { technology: "postgres", category: "storage", profile: null, settings_schema: {} };
    const fetchMock = vi.fn((_url: string) => Promise.resolve(json(detail)));
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await useTechnologyStore.getState().fetchSchema("postgres");
    await useTechnologyStore.getState().fetchSchema("postgres");
    await useTechnologyStore.getState().fetchSchema("");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/v1/technologies/postgres");
    expect(useTechnologyStore.getState().schemas.postgres).toEqual({ status: "loaded", detail });
  });

  it("an unknown technology is 'unknown', not an error", async () => {
    globalThis.fetch = vi.fn(() =>
      Promise.resolve(json({ error: "unknown_technology", message: "no", detail: {} }, 404)),
    ) as unknown as typeof fetch;
    await useTechnologyStore.getState().fetchSchema("kafka");
    expect(useTechnologyStore.getState().schemas.kafka).toEqual({ status: "unknown" });
  });

  it("any other failure is an error, and is retried on the next ask", async () => {
    globalThis.fetch = vi.fn(() =>
      Promise.resolve(json({ error: "boom", message: "server fell over", detail: {} }, 500)),
    ) as unknown as typeof fetch;
    await useTechnologyStore.getState().fetchSchema("postgres");
    expect(useTechnologyStore.getState().schemas.postgres).toEqual({
      status: "error",
      message: "server fell over",
    });

    const fetchMock = vi.fn(() =>
      Promise.resolve(json({ technology: "postgres", category: "storage", profile: null, settings_schema: null })),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    await useTechnologyStore.getState().fetchSchema("postgres");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(useTechnologyStore.getState().schemas.postgres?.status).toBe("loaded");
  });
});
