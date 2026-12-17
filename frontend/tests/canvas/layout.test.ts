import { describe, it, expect } from "vitest";
import {
  CANVAS_LAYOUT_VERSION,
  COLUMN_WIDTH,
  ROW_HEIGHT,
  defaultPosition,
  positionOf,
  readPositions,
  writePositions,
} from "../../src/canvas/layout";
import { emptyProject, type ProjectDocument, type StackCategory } from "../../src/api/model";

function project(
  components: [string, StackCategory][],
  metadata?: Record<string, unknown>,
): ProjectDocument {
  return {
    ...emptyProject(),
    name: "a",
    components: components.map(([id, category]) => ({ id, technology: "t", category })),
    ...(metadata ? { metadata } : {}),
  };
}

describe("readPositions", () => {
  it("reads a version-1 block", () => {
    const p = project([["db", "storage"]], {
      canvas: { version: 1, positions: { db: { x: 10, y: -5 } } },
    });
    expect(readPositions(p)).toEqual({ db: { x: 10, y: -5 } });
  });

  it.each([
    ["no metadata", undefined],
    ["no canvas block", { owner: "data-team" }],
    ["a canvas block that is not an object", { canvas: "nope" }],
    ["an unknown version", { canvas: { version: 2, positions: { db: { x: 1, y: 1 } } } }],
    ["positions that are not an object", { canvas: { version: 1, positions: [] as unknown } }],
  ])("reads %s as no positions", (_label, metadata) => {
    expect(readPositions(project([["db", "storage"]], metadata))).toEqual({});
  });

  it("skips a malformed entry and keeps the rest", () => {
    const p = project([["db", "storage"]], {
      canvas: {
        version: 1,
        positions: { db: { x: 1, y: 2 }, bad: { x: "1", y: 2 }, inf: { x: Infinity, y: 0 }, nul: null },
      },
    });
    expect(readPositions(p)).toEqual({ db: { x: 1, y: 2 } });
  });
});

describe("defaultPosition", () => {
  it("puts categories in pipeline-order columns, skipping empty ones, stacked by order", () => {
    const p = project([
      ["bi", "visualization"],
      ["db", "storage"],
      ["dbt", "transformation"],
      ["db2", "storage"],
    ]);
    expect(defaultPosition(p, 1)).toEqual({ x: 0, y: 0 });
    expect(defaultPosition(p, 3)).toEqual({ x: 0, y: ROW_HEIGHT });
    expect(defaultPosition(p, 2)).toEqual({ x: COLUMN_WIDTH, y: 0 });
    expect(defaultPosition(p, 0)).toEqual({ x: 2 * COLUMN_WIDTH, y: 0 });
  });

  it("places a category it does not order in a last column", () => {
    const p = project([
      ["db", "storage"],
      ["x", "infrastructure" as StackCategory],
    ]);
    expect(defaultPosition(p, 1)).toEqual({ x: COLUMN_WIDTH, y: 0 });
  });
});

describe("positionOf", () => {
  it("prefers the stored position, falling back to the default", () => {
    const p = project([["db", "storage"], ["bi", "visualization"]], {
      canvas: { version: 1, positions: { bi: { x: 500, y: 7 } } },
    });
    expect(positionOf(p, 1)).toEqual({ x: 500, y: 7 });
    expect(positionOf(p, 0)).toEqual({ x: 0, y: 0 });
  });
});

describe("writePositions", () => {
  it("writes a versioned block and keeps other metadata", () => {
    const p = project([["db", "storage"]], { owner: "data-team" });
    writePositions(p, { db: { x: 1, y: 2 } });
    expect(p.metadata).toEqual({
      owner: "data-team",
      canvas: { version: CANVAS_LAYOUT_VERSION, positions: { db: { x: 1, y: 2 } } },
    });
  });

  it("drops positions for ids that are not components", () => {
    const p = project([["db", "storage"]]);
    writePositions(p, { db: { x: 1, y: 2 }, gone: { x: 0, y: 0 } });
    expect(readPositions(p)).toEqual({ db: { x: 1, y: 2 } });
  });

  it("an empty set removes the block, and an emptied metadata", () => {
    const p = project([["db", "storage"]], { canvas: { version: 1, positions: {} } });
    writePositions(p, {});
    expect("metadata" in p).toBe(false);

    const q = project([["db", "storage"]], { owner: "x", canvas: {} });
    writePositions(q, {});
    expect(q.metadata).toEqual({ owner: "x" });
  });
});
