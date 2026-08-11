import { describe, it, expect, vi, beforeEach } from "vitest";
import { usePersistenceStore } from "../../src/state/persistenceStore";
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

const SAVED = {
  name: "analytics",
  version: "0.1.0",
  version_number: 3,
  schema_version: 1,
  created_at: "2026-08-11T09:14:22Z",
};

beforeEach(() => {
  vi.restoreAllMocks();
  usePersistenceStore.getState().clear();
});

describe("persistenceStore.save", () => {
  it("records the version the save produced", async () => {
    mockOnce(SAVED, 201);

    await usePersistenceStore.getState().save(DRAFT);

    const state = usePersistenceStore.getState();
    expect(state.lastSaved?.version_number).toBe(3);
    expect(state.lastSaved?.version).toBe("0.1.0");
    expect(state.saving).toBe(false);
  });

  it("surfaces an unreachable store rather than throwing", async () => {
    mockOnce(
      { error: "database_unavailable", message: "The project store cannot be reached", detail: {} },
      503,
    );

    await usePersistenceStore.getState().save(DRAFT);

    expect(usePersistenceStore.getState().error).not.toBeNull();
    expect(usePersistenceStore.getState().lastSaved).toBeNull();
  });
});

describe("persistenceStore listing and history", () => {
  it("lists projects", async () => {
    mockOnce({
      projects: [
        {
          name: "analytics",
          latest_version: "0.3.0",
          version_count: 3,
          last_modified: "2026-08-11T09:14:22Z",
        },
      ],
    });

    await usePersistenceStore.getState().listProjects();

    expect(usePersistenceStore.getState().projects[0].version_count).toBe(3);
  });

  it("an empty store is an empty list, not an error", async () => {
    mockOnce({ projects: [] });

    await usePersistenceStore.getState().listProjects();

    const state = usePersistenceStore.getState();
    expect(state.projects).toEqual([]);
    expect(state.error).toBeNull();
  });

  it("keeps both version numbers, which are not the same number", async () => {
    // Three saves may all carry "0.1.0"; only version_number tells them apart.
    mockOnce({
      name: "analytics",
      versions: [
        { version_number: 3, version: "0.1.0", schema_version: 1, created_at: "c" },
        { version_number: 2, version: "0.1.0", schema_version: 1, created_at: "b" },
        { version_number: 1, version: "0.1.0", schema_version: 1, created_at: "a" },
      ],
    });

    await usePersistenceStore.getState().openVersions("analytics");

    const versions = usePersistenceStore.getState().versions;
    expect(versions.map((v) => v.version_number)).toEqual([3, 2, 1]);
    expect(new Set(versions.map((v) => v.version))).toEqual(new Set(["0.1.0"]));
    expect(usePersistenceStore.getState().selected).toBe("analytics");
  });

  it("a missing project clears the version list", async () => {
    mockOnce({ error: "project_not_found", message: "No project 'nope'", detail: {} }, 404);

    await usePersistenceStore.getState().openVersions("nope");

    expect(usePersistenceStore.getState().versions).toEqual([]);
    expect(usePersistenceStore.getState().error).not.toBeNull();
  });
});

describe("persistenceStore.load", () => {
  it("loads by version_number, the unambiguous address", async () => {
    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(jsonResponse({ project: DRAFT })),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const loaded: ProjectDocument[] = [];
    await usePersistenceStore.getState().load("analytics", 2, (doc) => loaded.push(doc));

    expect(fetchMock.mock.calls[0][0]).toBe("/v1/projects/analytics/versions/2");
    expect(loaded[0]).toEqual(DRAFT);
  });

  it("does not call back when the version is missing", async () => {
    mockOnce({ error: "project_not_found", message: "no version 99", detail: {} }, 404);

    const loaded: unknown[] = [];
    await usePersistenceStore.getState().load("analytics", 99, (doc) => loaded.push(doc));

    expect(loaded).toEqual([]);
    expect(usePersistenceStore.getState().error).not.toBeNull();
  });
});

describe("persistenceStore optimistic concurrency", () => {
  it("sends no If-Match for a draft that has never been saved", async () => {
    // A first save is not a conflict.
    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(jsonResponse(SAVED, 201)),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await usePersistenceStore.getState().save(DRAFT);

    const init = fetchMock.mock.calls[0][1];
    const headers = (init?.headers ?? {}) as Record<string, string>;
    expect(headers["If-Match"]).toBeUndefined();
  });

  it("rebases on the version a save produced, and sends it next time", async () => {
    mockOnce(SAVED, 201);
    await usePersistenceStore.getState().save(DRAFT);
    expect(usePersistenceStore.getState().baseVersion).toBe(3);

    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(jsonResponse({ ...SAVED, version_number: 4 }, 201)),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    await usePersistenceStore.getState().save(DRAFT);

    const headers = (fetchMock.mock.calls[0][1]?.headers ?? {}) as Record<string, string>;
    expect(headers["If-Match"]).toBe('"3"');
    expect(usePersistenceStore.getState().baseVersion).toBe(4);
  });

  it("rebases on a loaded version, using the ETag the server sent", async () => {
    globalThis.fetch = vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify({ project: DRAFT }), {
          status: 200,
          headers: { "content-type": "application/json", ETag: '"7"' },
        }),
      ),
    ) as typeof fetch;

    await usePersistenceStore.getState().load("analytics", 7, () => {});

    expect(usePersistenceStore.getState().baseVersion).toBe(7);
  });

  it("a 409 becomes a conflict with the version to load, not a generic error", async () => {
    mockOnce(SAVED, 201);
    await usePersistenceStore.getState().save(DRAFT);

    mockOnce(
      {
        error: "version_conflict",
        message: "Project 'analytics' is at version 9, not the version 3 this save expected. ...",
        detail: { name: "analytics", expected: 3, actual: 9 },
      },
      409,
    );
    await usePersistenceStore.getState().save(DRAFT);

    const state = usePersistenceStore.getState();
    expect(state.error).toBeNull();
    expect(state.conflict).toEqual({
      name: "analytics",
      expected: 3,
      actual: 9,
      message: expect.stringContaining("version 9") as unknown as string,
    });
    // The base is NOT advanced by a refused save.
    expect(state.baseVersion).toBe(3);
  });

  it("resolving a conflict loads the newer version and clears it", async () => {
    mockOnce(SAVED, 201);
    await usePersistenceStore.getState().save(DRAFT);
    mockOnce(
      {
        error: "version_conflict",
        message: "conflict",
        detail: { name: "analytics", expected: 3, actual: 9 },
      },
      409,
    );
    await usePersistenceStore.getState().save(DRAFT);

    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(
        new Response(JSON.stringify({ project: DRAFT }), {
          status: 200,
          headers: { "content-type": "application/json", ETag: '"9"' },
        }),
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const loaded: ProjectDocument[] = [];
    await usePersistenceStore.getState().resolveConflict((doc) => loaded.push(doc));

    expect(fetchMock.mock.calls[0][0]).toBe("/v1/projects/analytics/versions/9");
    expect(loaded).toHaveLength(1);
    expect(usePersistenceStore.getState().conflict).toBeNull();
    expect(usePersistenceStore.getState().baseVersion).toBe(9);
  });

  it("resolving with no conflict does nothing", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(jsonResponse({ project: DRAFT })));
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await usePersistenceStore.getState().resolveConflict(() => {});

    expect(fetchMock).not.toHaveBeenCalled();
  });
});
