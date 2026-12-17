import { describe, it, expect } from "vitest";
import {
  connectionRefusal,
  describeComponent,
  describeConnection,
  edgeId,
  indexOfEdge,
  indexOfNode,
  issuesFor,
  nodeId,
  toEdges,
  toNodes,
} from "../../src/canvas/graph";
import { emptyProject, type ProjectDocument } from "../../src/api/model";
import type { Issue, ValidateResult } from "../../src/api/client";

const DRAFT: ProjectDocument = {
  ...emptyProject(),
  name: "a",
  components: [
    { id: "ingest", technology: "kafka", category: "streaming" },
    { id: "db", technology: "postgres", category: "storage" },
  ],
  connections: [{ source: "ingest", target: "db", role: "writes-to" }],
  metadata: { canvas: { version: 1, positions: { db: { x: 300, y: 40 } } } },
};

const issue = (components: string[], severity: Issue["severity"] = "error"): Issue => ({
  rule: "r",
  severity,
  message: "m",
  remedy: "",
  components,
  path: "",
});

const REPORT: ValidateResult = {
  project: "a",
  valid: false,
  summary: "2 errors",
  issues: [issue(["db"]), issue(["db", "ingest"], "warning")],
};

describe("ids", () => {
  it("round-trip between indices and React Flow ids", () => {
    expect(indexOfNode(nodeId(3))).toBe(3);
    expect(indexOfEdge(edgeId(0))).toBe(0);
    expect(indexOfNode("e1")).toBe(-1);
    expect(indexOfEdge("c1")).toBe(-1);
  });
});

describe("toNodes", () => {
  it("is one node per component, keyed by index, positioned from the draft", () => {
    const nodes = toNodes(DRAFT, null, null);
    expect(nodes.map((n) => n.id)).toEqual(["c0", "c1"]);
    expect(nodes[1].position).toEqual({ x: 300, y: 40 });
    expect(nodes[0].type).toBe("component");
  });

  it("carries the issues that name each component, and says so in its label", () => {
    const nodes = toNodes(DRAFT, REPORT, null);
    expect(nodes[1].data.issues).toHaveLength(2);
    expect(nodes[0].data.issues).toHaveLength(1);
    expect(nodes[1].ariaLabel).toBe("db: postgres, storage, 2 issues");
    expect(nodes[0].ariaLabel).toBe("ingest: kafka, streaming, 1 issue");
  });

  it("marks the selection, and an in-flight drag wins over the stored position", () => {
    const nodes = toNodes(DRAFT, null, { kind: "component", index: 1 }, { c1: { x: 1, y: 1 } });
    expect(nodes[1].selected).toBe(true);
    expect(nodes[0].selected).toBe(false);
    expect(nodes[1].position).toEqual({ x: 1, y: 1 });
  });
});

describe("toEdges", () => {
  it("is one edge per connection, between the nodes of the named components", () => {
    const edges = toEdges(DRAFT, { kind: "connection", index: 0 });
    expect(edges).toHaveLength(1);
    expect(edges[0]).toMatchObject({ id: "e0", source: "c0", target: "c1", label: "writes-to" });
    expect(edges[0].selected).toBe(true);
    expect(edges[0].ariaLabel).toBe("ingest writes-to db");
  });

  it("skips a connection naming a component that does not exist, keeping indices stable", () => {
    const draft = {
      ...DRAFT,
      connections: [
        { source: "ingest", target: "nowhere", role: "writes-to" },
        { source: "ingest", target: "db", role: "" },
      ],
    };
    const edges = toEdges(draft, null);
    expect(edges.map((e) => e.id)).toEqual(["e1"]);
    expect(edges[0].label).toBe("(no role)");
  });
});

describe("descriptions", () => {
  it("name an unnamed component and a half-filled connection", () => {
    expect(
      describeComponent({ id: "", technology: "", category: "storage" }, []),
    ).toBe("unnamed component: no technology, storage, no issues");
    expect(describeConnection({ source: "", target: "b", role: "" })).toBe("? (no role) b");
  });
});

describe("issuesFor", () => {
  it("is empty without a report or an id", () => {
    expect(issuesFor(null, "db")).toEqual([]);
    expect(issuesFor(REPORT, "")).toEqual([]);
  });
});

describe("connectionRefusal", () => {
  it("refuses what the core cannot represent, and nothing else", () => {
    expect(connectionRefusal(DRAFT, { source: "db", target: "db", role: "reads-from" })).toMatch(
      /itself/,
    );
    expect(
      connectionRefusal(DRAFT, { source: "ingest", target: "db", role: "writes-to" }),
    ).toMatch(/already/);
    expect(connectionRefusal(DRAFT, { source: "ingest", target: "db", role: "depends-on" })).toBeNull();
    expect(
      connectionRefusal({ ...DRAFT, connections: undefined }, { source: "a", target: "b", role: "x" }),
    ).toBeNull();
  });
});
