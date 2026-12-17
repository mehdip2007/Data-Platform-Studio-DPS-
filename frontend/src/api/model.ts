/**
 * Project document types — the canonical model the Wizard builds.
 *
 * These types describe the JSON form of `dps.project.yaml`, the same document the
 * API accepts (ADR-0013: the wire format is the canonical document, not an API
 * type). They are hand-keyed off `docs/reference/project-model.schema.json` and
 * the committed example at `docs/examples/minimal-lakehouse.yaml`.
 *
 * The response shapes (ValidateResponse, IssueModel, etc.) are GENERATED from
 * the committed OpenAPI schema in `openapi.d.ts`. These types — the *request*
 * side — describe the model the user is editing, which the OpenAPI schema treats
 * as an opaque `{ [key: string]: unknown }`.
 */

/** The stack categories the model recognizes. Mirrors `StackCategory` in core. */
export const STACK_CATEGORIES = [
  "storage",
  "streaming",
  "processing",
  "transformation",
  "scheduling",
  "warehouse",
  "visualization",
  "monitoring",
  "observability",
  "data_quality",
  "machine_learning",
  "lakehouse",
] as const;

export type StackCategory = (typeof STACK_CATEGORIES)[number];

/** A reference to a secret — never a value. ADR-0003, load-bearing. */
export interface SecretRef {
  key: string;
  description?: string;
}

export interface Volume {
  name: string;
  mount_path: string;
  size_gb?: number;
}

export interface Port {
  name: string;
  container_port: number;
  host_port?: number;
}

export interface Resources {
  cpu?: number;
  memory_mb?: number;
  replicas?: number;
}

/**
 * A component — one technology in the architecture.
 *
 * `settings` is opaque to core (ADR-0003) and plugin-defined. The Wizard
 * renders a form for it from the plugin's settings schema (ADR-0017); the
 * server, not the form, decides whether the values are acceptable.
 */
export interface Component {
  id: string;
  technology: string;
  category: StackCategory;
  version?: string;
  display_name?: string;
  description?: string;
  settings?: Record<string, unknown>;
  resources?: Resources;
  volumes?: Volume[];
  ports?: Port[];
  secrets?: SecretRef[];
}

/** The roles a connection can have - `ConnectionRole` in the core. */
export const CONNECTION_ROLES = [
  "reads-from",
  "writes-to",
  "queries",
  "orchestrates",
  "monitors",
  "authenticates-with",
  "depends-on",
] as const;

/** A directed connection between two components, with a role. */
export interface Connection {
  source: string;
  target: string;
  role: string;
  description?: string;
}

export type EnvironmentKind = "local" | "production" | string;

export interface Environment {
  name: string;
  kind: EnvironmentKind;
  description?: string;
  variables?: Record<string, string>;
}

/**
 * The canonical project document — byte-for-byte the JSON form of
 * `dps.project.yaml`. This is what `projectStore.toDocument()` produces and
 * what every POST body sends under `project`.
 */
export interface ProjectDocument {
  schema_version: number;
  name: string;
  display_name?: string;
  description?: string;
  version: string;
  components: Component[];
  connections?: Connection[];
  environments?: Environment[];
  /** Free-form; the core never reads it. The Canvas keeps its layout under `canvas` (ADR-0019). */
  metadata?: Record<string, unknown>;
}

/** An empty project, the starting point for the Wizard. */
export function emptyProject(): ProjectDocument {
  return {
    schema_version: 1,
    name: "",
    version: "0.1.0",
    components: [],
  };
}
