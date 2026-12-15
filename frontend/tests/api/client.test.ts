import { describe, it, expect, vi, beforeEach } from "vitest";
import { api, ApiError } from "../../src/api/client";

// Mock global fetch so tests never touch the network.
function mockFetch(response: Response | Promise<Response>) {
  globalThis.fetch = vi.fn(() => Promise.resolve(response)) as typeof fetch;
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("api.validate", () => {
  it("posts the project and returns a typed ValidateResult", async () => {
    const project = { schema_version: 1, name: "analytics", version: "0.1.0" };
    mockFetch(
      jsonResponse(200, {
        project: "analytics",
        valid: false,
        summary: "1 error, 1 warning",
        issues: [
          {
            rule: "technology.unknown",
            severity: "error",
            message: "no plugin provides technology 'clickhouse'",
            remedy: "Install the 'clickhouse' plugin",
            components: ["warehouse"],
            path: "",
          },
          {
            rule: "deps.warehouse-without-source",
            severity: "warning",
            message: "nothing loads into it",
            remedy: "Add a processing component",
            components: ["warehouse"],
            path: "",
          },
        ],
      }),
    );

    const result = await api.validate(project);

    expect(result.valid).toBe(false);
    expect(result.summary).toBe("1 error, 1 warning");
    expect(result.issues).toHaveLength(2);
    expect(result.issues[0].severity).toBe("error");
    expect(result.issues[1].severity).toBe("warning");

    // Verify the request shape.
    expect(fetch).toHaveBeenCalledWith("/v1/validate", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ project }),
    });
  });

  it("coerces an unknown severity to 'info' rather than crashing", async () => {
    mockFetch(
      jsonResponse(200, {
        project: "test",
        valid: true,
        summary: "",
        issues: [
          {
            rule: "some.future-rule",
            severity: "critical", // not in the Severity union
            message: "...",
            remedy: "...",
            components: [],
            path: "",
          },
        ],
      }),
    );

    const result = await api.validate({});
    expect(result.issues[0].severity).toBe("info");
  });

  it("throws ApiError with the code string on a 422", async () => {
    mockFetch(
      jsonResponse(422, {
        error: "invalid_document",
        message: "The document is not a valid project",
        detail: [{ loc: ["name"], msg: "field required", type: "missing" }],
      }),
    );

    await expect(api.validate({})).rejects.toMatchObject({
      name: "ApiError",
      status: 422,
      code: "invalid_document",
      message: "The document is not a valid project",
    });
  });

  it("throws NetworkError when fetch rejects", async () => {
    globalThis.fetch = vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))) as typeof fetch;

    await expect(api.validate({})).rejects.toMatchObject({
      name: "NetworkError",
    });
  });
});

describe("api (persistence endpoints, typed but unused in increment 1)", () => {
  it("saveProject posts and expects 201", async () => {
    mockFetch(
      jsonResponse(201, {
        name: "analytics",
        version: "0.1.0",
        version_number: 1,
        schema_version: 1,
        created_at: "2026-08-10T12:00:00Z",
      }),
    );

    const result = await api.saveProject({ name: "analytics" });
    expect(result.version_number).toBe(1);

    const calls = vi.mocked(fetch).mock.calls;
    expect(calls[0][0]).toBe("/v1/projects");
  });

  it("listProjects returns a ProjectsResponse", async () => {
    mockFetch(
      jsonResponse(200, {
        projects: [],
      }),
    );

    const result = await api.listProjects();
    expect(result.projects).toEqual([]);
  });

  it("loadProject encodes the name and version query", async () => {
    mockFetch(jsonResponse(200, { project: { name: "test" } }));

    await api.loadProject("my project", "1.0.0");

    const calls = vi.mocked(fetch).mock.calls;
    expect(calls[0][0]).toBe("/v1/projects/my%20project?version=1.0.0");
  });

  it("deleteProject returns void on 204", async () => {
    mockFetch(new Response(null, { status: 204 }));

    await expect(api.deleteProject("analytics")).resolves.toBeUndefined();
  });

  it("deleteProject throws ApiError on 404", async () => {
    mockFetch(
      jsonResponse(404, {
        error: "project_not_found",
        message: "No such project",
      }),
    );

    await expect(api.deleteProject("nope")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      code: "project_not_found",
    });
  });
});

describe("technology endpoints", () => {
  it("listTechnologies GETs the catalog", async () => {
    const fetchMock = vi.fn((_url: string) =>
      Promise.resolve(jsonResponse(200, { technologies: [] })),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    expect(await api.listTechnologies()).toEqual({ technologies: [] });
    expect(fetchMock.mock.calls[0][0]).toBe("/v1/technologies");
  });

  it("getTechnology encodes the name", async () => {
    const fetchMock = vi.fn((_url: string) =>
      Promise.resolve(
        jsonResponse(200, { technology: "a b", category: "storage", profile: null, settings_schema: null }),
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    await api.getTechnology("a b");
    expect(fetchMock.mock.calls[0][0]).toBe("/v1/technologies/a%20b");
  });

  it("getTechnology throws unknown_technology on 404", async () => {
    mockFetch(jsonResponse(404, { error: "unknown_technology", message: "no", detail: {} }));
    await expect(api.getTechnology("kafka")).rejects.toMatchObject({ code: "unknown_technology" });
  });
});

describe("ApiError", () => {
  it("carries status, code, message, and detail", () => {
    const err = new ApiError(503, {
      error: "database_unavailable",
      message: "The store is not configured",
      detail: null,
    });

    expect(err.status).toBe(503);
    expect(err.code).toBe("database_unavailable");
    expect(err.message).toBe("The store is not configured");
    expect(err.detail).toBeNull();
    expect(err.name).toBe("ApiError");
  });
});
