/**
 * Typed API client for the DPS HTTP API.
 *
 * Every endpoint is typed against the GENERATED OpenAPI types in `openapi.d.ts`.
 * Every endpoint the API offers has a method here; the Wizard uses all of them.
 *
 * The client talks same-origin (`/v1`), which the Vite dev proxy routes to
 * `dps serve` on `127.0.0.1:8000`. No CORS, no baseURL — see ADR-0014.
 */

import type { components } from "./openapi";

// --- Response types (from the generated OpenAPI schema) -----------------------

type ValidateResponse = components["schemas"]["ValidateResponse"];
type RecommendResponse = components["schemas"]["RecommendResponse"];
type GenerateResponse = components["schemas"]["GenerateResponse"];
type SuggestionModel = components["schemas"]["SuggestionModel"];
type RejectedModel = components["schemas"]["RejectedModel"];
type SavedVersion = components["schemas"]["SavedVersion"];
type ProjectSummary = components["schemas"]["ProjectSummary"];
type ProjectsResponse = components["schemas"]["ProjectsResponse"];
type VersionEntry = components["schemas"]["VersionEntry"];
type VersionsResponse = components["schemas"]["VersionsResponse"];
type TechnologySummary = components["schemas"]["TechnologySummary"];
type TechnologyDetail = components["schemas"]["TechnologyDetail"];
type TechnologiesResponse = components["schemas"]["TechnologiesResponse"];

export type {
  ValidateResponse,
  RecommendResponse,
  SuggestionModel,
  RejectedModel,
  GenerateResponse,
  SavedVersion,
  ProjectSummary,
  ProjectsResponse,
  VersionEntry,
  VersionsResponse,
  TechnologySummary,
  TechnologyDetail,
  TechnologiesResponse,
};

// --- Severity as a proper union (the API sends it as a string) ----------------

export type Severity = "error" | "warning" | "info";

/** An issue typed with a proper Severity union instead of a bare string. */
export interface Issue {
  rule: string;
  severity: Severity;
  message: string;
  remedy: string;
  components: string[];
  path: string;
}

export type ValidateResult = Omit<ValidateResponse, "issues"> & {
  issues: Issue[];
};

// --- Errors -------------------------------------------------------------------

/** The standard error body the API returns for every non-2xx (ADR-0013). */
export interface ErrorBody {
  error: string;
  message: string;
  detail?: unknown;
}

/**
 * An error from the API. Carries the `error` code string so callers can branch
 * on it (e.g. `validation_failed` vs `nothing_generated` — same status, different
 * fix).
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail: unknown;

  constructor(status: number, body: ErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.error;
    this.detail = body.detail;
  }
}

/** A network failure — the server could not be reached at all. */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

// --- Fetch wrapper ------------------------------------------------------------

async function postJSON<T>(
  path: string,
  body: unknown,
  expectStatus: number = 200,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "content-type": "application/json", ...extraHeaders },
      body: JSON.stringify(body),
    });
  } catch {
    throw new NetworkError(
      "Could not reach the DPS API. Is `dps serve` running on http://127.0.0.1:8000?",
    );
  }

  return handleResponse<T>(response, expectStatus);
}

async function getJSON<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path);
  } catch {
    throw new NetworkError(
      "Could not reach the DPS API. Is `dps serve` running on http://127.0.0.1:8000?",
    );
  }

  return handleResponse<T>(response, 200);
}

/** A loaded project plus the version it came from, as the server reported it. */
export interface Loaded {
  project: unknown;
  /**
   * The ETag's version_number, or null if the server sent none. Pass it back to
   * `saveProject` to make the next save a compare-and-swap (ADR-0016).
   */
  versionNumber: number | null;
}

/** GET, keeping the ETag. The tag and the body are the same version by construction. */
async function getWithETag<T extends { project: unknown }>(path: string): Promise<Loaded> {
  let response: Response;
  try {
    response = await fetch(path);
  } catch {
    throw new NetworkError(path);
  }
  const body = await handleResponse<T>(response, 200);
  return { project: body.project, versionNumber: parseETag(response.headers.get("ETag")) };
}

/** `"3"` -> 3. Anything else -> null: a tag we cannot read is one we must not send back. */
function parseETag(raw: string | null): number | null {
  if (raw === null) return null;
  const digits = raw.trim().replace(/^W\//, "").replace(/"/g, "");
  return /^\d+$/.test(digits) ? Number(digits) : null;
}

async function delete_(path: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(path, { method: "DELETE" });
  } catch {
    throw new NetworkError(
      "Could not reach the DPS API. Is `dps serve` running on http://127.0.0.1:8000?",
    );
  }

  if (response.status === 204) return;
  await handleResponse<never>(response, 204);
}

async function handleResponse<T>(response: Response, expectStatus: number): Promise<T> {
  if (response.status === expectStatus) {
    return (await response.json()) as T;
  }

  // Every non-2xx has the standard error body.
  let body: ErrorBody;
  try {
    body = (await response.json()) as ErrorBody;
  } catch {
    throw new ApiError(response.status, {
      error: "unknown",
      message: `Unexpected ${response.status} response with no JSON body`,
    });
  }
  throw new ApiError(response.status, body);
}

// --- Coercion: the API sends severity as a string; we want a union ------------

function coerceSeverity(raw: string): Severity {
  if (raw === "error" || raw === "warning" || raw === "info") return raw;
  // Unknown severities degrade to "info" rather than crashing — the API may
  // add a new level, and the UI should still render the issue.
  return "info";
}

function coerceIssues(response: ValidateResponse): ValidateResult {
  return {
    ...response,
    issues: response.issues.map((i) => ({
      ...i,
      severity: coerceSeverity(i.severity),
    })),
  };
}

// --- The endpoints --------------------------------------------------------------

export const api = {
  /** POST /v1/validate — validate a draft project. Stores nothing. */
  async validate(project: unknown): Promise<ValidateResult> {
    const raw = await postJSON<ValidateResponse>("/v1/validate", { project });
    return coerceIssues(raw);
  },

  /** POST /v1/recommend — suggest fixes for a draft. Stores nothing. */
  async recommend(project: unknown): Promise<RecommendResponse> {
    return postJSON<RecommendResponse>("/v1/recommend", { project });
  },

  /**
   * POST /v1/recommend/apply — apply one suggestion, get the derived project.
   *
   * The draft goes with the id because the server holds no project. The change
   * itself is computed in Python by `Suggestion.apply`, which re-runs the
   * model's invariants; deriving it here would be a second definition of the
   * model that does not (ADR-0015).
   *
   * Throws `ApiError` with code `unknown_suggestion` (404) when the id is not in
   * a fresh run — a stale id, or one already applied. `detail.available` carries
   * the ids that would work.
   */
  async applySuggestion(project: unknown, suggestionId: string): Promise<unknown> {
    const body = await postJSON<{ project: unknown }>("/v1/recommend/apply", {
      project,
      suggestion_id: suggestionId,
    });
    return body.project;
  },

  /** POST /v1/generate — render artifacts. Gated on validation. */
  async generate(project: unknown): Promise<GenerateResponse> {
    return postJSON<GenerateResponse>("/v1/generate", { project }, 200);
  },

  /** POST /v1/projects — save a project as a new version. */
  async saveProject(project: unknown, expectedVersion?: number | null): Promise<SavedVersion> {
    // If-Match turns the save into a compare-and-swap: refuse rather than silently append work
    // derived from a version someone else has already superseded (ADR-0016). Omitted for a draft
    // that has never been saved - a first save is not a conflict.
    const headers =
      expectedVersion === undefined || expectedVersion === null
        ? undefined
        : { "If-Match": `"${expectedVersion}"` };
    return postJSON<SavedVersion>("/v1/projects", { project }, 201, headers);
  },

  /** GET /v1/projects — list every stored project. */
  async listProjects(): Promise<ProjectsResponse> {
    return getJSON<ProjectsResponse>("/v1/projects");
  },

  /** GET /v1/projects/{name} — load the latest version, and its ETag. */
  async loadProject(name: string, version?: string): Promise<Loaded> {
    const query = version ? `?version=${encodeURIComponent(version)}` : "";
    return getWithETag<{ project: unknown }>(
      `/v1/projects/${encodeURIComponent(name)}${query}`,
    );
  },

  /** GET /v1/projects/{name}/versions — version history, newest first. */
  async listVersions(name: string): Promise<VersionsResponse> {
    return getJSON<VersionsResponse>(
      `/v1/projects/${encodeURIComponent(name)}/versions`,
    );
  },

  /** GET /v1/projects/{name}/versions/{n} — the exact version. */
  async loadVersion(name: string, versionNumber: number): Promise<Loaded> {
    return getWithETag<{ project: unknown }>(
      `/v1/projects/${encodeURIComponent(name)}/versions/${versionNumber}`,
    );
  },

  /** GET /v1/technologies — what is installed on this server (ADR-0017). */
  async listTechnologies(): Promise<TechnologiesResponse> {
    return getJSON<TechnologiesResponse>("/v1/technologies");
  },

  /**
   * GET /v1/technologies/{technology} — one technology and its settings schema.
   *
   * The schema is for rendering a form. Nothing in the Wizard validates against
   * it; `/v1/validate` does (ADR-0017). Throws `ApiError` `unknown_technology`
   * (404) when nothing installed provides it.
   */
  async getTechnology(technology: string): Promise<TechnologyDetail> {
    return getJSON<TechnologyDetail>(`/v1/technologies/${encodeURIComponent(technology)}`);
  },

  /** DELETE /v1/projects/{name} — delete a project and all its versions. */
  async deleteProject(name: string): Promise<void> {
    return delete_(`/v1/projects/${encodeURIComponent(name)}`);
  },
};
