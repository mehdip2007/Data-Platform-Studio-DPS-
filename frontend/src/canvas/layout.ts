/**
 * Canvas layout - where each component's node sits (ADR-0019).
 *
 * Positions the user chose live in the draft under `metadata.canvas`, keyed by
 * component id. A component without one is placed by `defaultPosition`, which is
 * computed on every render and never written: opening a project in the Canvas
 * does not change it.
 *
 * Pure functions only; `projectStore` calls `withPosition` and friends inside its
 * Immer producers, and the Canvas calls `positionOf` to render.
 */

import type { ProjectDocument } from "../api/model";

/** The shape version of the `metadata.canvas` block - not the project's `schema_version`. */
export const CANVAS_LAYOUT_VERSION = 1;

export interface Position {
  x: number;
  y: number;
}

export type Positions = Record<string, Position>;

/** Horizontal gap between category columns, and vertical gap between nodes in one. */
export const COLUMN_WIDTH = 240;
export const ROW_HEIGHT = 120;

/**
 * Pipeline order, left to right: where data comes from, what moves and shapes it,
 * where it lands, and what watches it. Any category not listed goes last.
 */
const COLUMN_ORDER: readonly string[] = [
  "storage",
  "streaming",
  "processing",
  "transformation",
  "lakehouse",
  "warehouse",
  "machine_learning",
  "data_quality",
  "scheduling",
  "visualization",
  "monitoring",
  "observability",
];

function isPosition(value: unknown): value is Position {
  if (value === null || typeof value !== "object") return false;
  const { x, y } = value as Record<string, unknown>;
  return typeof x === "number" && Number.isFinite(x) && typeof y === "number" && Number.isFinite(y);
}

/**
 * The positions stored in the draft. A block of a version this build does not
 * understand, or of the wrong shape, reads as "no positions" - the Canvas lays
 * out from scratch rather than failing (ADR-0019).
 */
export function readPositions(project: ProjectDocument): Positions {
  const canvas = project.metadata?.canvas;
  if (canvas === null || typeof canvas !== "object") return {};
  const { version, positions } = canvas as Record<string, unknown>;
  if (version !== CANVAS_LAYOUT_VERSION) return {};
  if (positions === null || typeof positions !== "object") return {};
  const result: Positions = {};
  for (const [id, value] of Object.entries(positions as Record<string, unknown>)) {
    if (isPosition(value)) result[id] = { x: value.x, y: value.y };
  }
  return result;
}

function columnOf(category: string): number {
  const index = COLUMN_ORDER.indexOf(category);
  return index === -1 ? COLUMN_ORDER.length : index;
}

/**
 * Where an unplaced component goes: a column per category in pipeline order,
 * stacked by declaration order within it. Empty columns are skipped, so a small
 * project stays compact. Deterministic, so the same draft lays out the same way.
 */
export function defaultPosition(project: ProjectDocument, index: number): Position {
  const used = [...new Set(project.components.map((c) => columnOf(c.category)))].sort(
    (a, b) => a - b,
  );
  const component = project.components[index];
  const column = columnOf(component.category);
  const row = project.components
    .slice(0, index)
    .filter((c) => columnOf(c.category) === column).length;
  return { x: used.indexOf(column) * COLUMN_WIDTH, y: row * ROW_HEIGHT };
}

/** The position to render a component at: the stored one, else the default. */
export function positionOf(project: ProjectDocument, index: number, stored?: Positions): Position {
  const positions = stored ?? readPositions(project);
  const id = project.components[index]?.id;
  return (id ? positions[id] : undefined) ?? defaultPosition(project, index);
}

/**
 * Write `positions` back into the draft's metadata, keeping every other
 * `metadata` key. Positions for ids that are not a component are dropped, and an
 * empty set removes the block (and an emptied `metadata`) entirely. An id that is
 * momentarily empty (mid-rename) keeps its position.
 */
export function writePositions(project: ProjectDocument, positions: Positions): void {
  const ids = new Set(project.components.map((c) => c.id));
  const kept: Positions = {};
  for (const [id, position] of Object.entries(positions)) {
    if (ids.has(id)) kept[id] = position;
  }
  const metadata = { ...(project.metadata ?? {}) };
  if (Object.keys(kept).length === 0) delete metadata.canvas;
  else metadata.canvas = { version: CANVAS_LAYOUT_VERSION, positions: kept };
  if (Object.keys(metadata).length === 0) delete project.metadata;
  else project.metadata = metadata;
}
