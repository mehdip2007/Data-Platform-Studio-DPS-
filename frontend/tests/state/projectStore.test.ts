import { describe, it, expect, beforeEach } from "vitest";
import { useProjectStore } from "../../src/state/projectStore";
import { emptyProject } from "../../src/api/model";

beforeEach(() => {
  useProjectStore.getState().reset();
});

describe("projectStore — metadata", () => {
  it("starts with an empty project", () => {
    const doc = useProjectStore.getState().toDocument();
    expect(doc.schema_version).toBe(1);
    expect(doc.name).toBe("");
    expect(doc.components).toEqual([]);
  });

  it("setMeta updates top-level fields", () => {
    useProjectStore.getState().setMeta({
      name: "analytics",
      display_name: "Analytics Platform",
      version: "2.0.0",
    });

    const doc = useProjectStore.getState().toDocument();
    expect(doc.name).toBe("analytics");
    expect(doc.display_name).toBe("Analytics Platform");
    expect(doc.version).toBe("2.0.0");
  });
});

describe("projectStore — components", () => {
  it("addComponent appends a blank component", () => {
    useProjectStore.getState().addComponent();

    const doc = useProjectStore.getState().toDocument();
    expect(doc.components).toHaveLength(1);
    expect(doc.components[0].category).toBe("storage");
  });

  it("updateComponent merges fields into the right component", () => {
    useProjectStore.getState().addComponent();
    useProjectStore.getState().addComponent();

    useProjectStore.getState().updateComponent(0, {
      id: "warehouse",
      technology: "clickhouse",
      category: "warehouse",
    });
    useProjectStore.getState().updateComponent(1, {
      id: "dbt",
      technology: "dbt",
      category: "transformation",
    });

    const doc = useProjectStore.getState().toDocument();
    expect(doc.components[0].id).toBe("warehouse");
    expect(doc.components[1].id).toBe("dbt");
  });

  it("removeComponent removes the right one", () => {
    useProjectStore.getState().addComponent();
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(0, { id: "first" });
    useProjectStore.getState().updateComponent(1, { id: "second" });

    useProjectStore.getState().removeComponent(0);

    const doc = useProjectStore.getState().toDocument();
    expect(doc.components).toHaveLength(1);
    expect(doc.components[0].id).toBe("second");
  });

  it("updateComponent on a non-existent index is a no-op", () => {
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(99, { id: "ghost" });

    const doc = useProjectStore.getState().toDocument();
    expect(doc.components).toHaveLength(1);
    expect(doc.components[0].id).toBe("");
  });
});

describe("projectStore — connections", () => {
  it("addConnection creates the connections array lazily", () => {
    const doc = useProjectStore.getState().toDocument();
    expect(doc.connections).toBeUndefined();

    useProjectStore.getState().addConnection({
      source: "spark",
      target: "kafka",
      role: "reads-from",
    });

    const updated = useProjectStore.getState().toDocument();
    expect(updated.connections).toEqual([
      { source: "spark", target: "kafka", role: "reads-from" },
    ]);
  });

  it("removeConnection removes the right one", () => {
    useProjectStore.getState().addConnection({ source: "a", target: "b", role: "x" });
    useProjectStore.getState().addConnection({ source: "c", target: "d", role: "y" });

    useProjectStore.getState().removeConnection(0);

    const doc = useProjectStore.getState().toDocument();
    expect(doc.connections).toEqual([{ source: "c", target: "d", role: "y" }]);
  });
});

describe("projectStore — environments", () => {
  it("addEnvironment creates the environments array lazily", () => {
    expect(useProjectStore.getState().toDocument().environments).toBeUndefined();

    useProjectStore.getState().addEnvironment({
      name: "local",
      kind: "local",
      variables: { LOG_LEVEL: "debug" },
    });

    const doc = useProjectStore.getState().toDocument();
    expect(doc.environments).toEqual([
      { name: "local", kind: "local", variables: { LOG_LEVEL: "debug" } },
    ]);
  });

  it("removeEnvironment removes the right one", () => {
    useProjectStore.getState().addEnvironment({ name: "local", kind: "local" });
    useProjectStore.getState().addEnvironment({ name: "prod", kind: "production" });

    useProjectStore.getState().removeEnvironment(0);

    const doc = useProjectStore.getState().toDocument();
    expect(doc.environments).toEqual([{ name: "prod", kind: "production" }]);
  });
});

describe("projectStore — lifecycle", () => {
  it("reset restores an empty project", () => {
    useProjectStore.getState().addComponent();
    useProjectStore.getState().setMeta({ name: "test" });

    useProjectStore.getState().reset();

    const doc = useProjectStore.getState().toDocument();
    expect(doc).toEqual(emptyProject());
  });

  it("loadDocument replaces the entire project", () => {
    const doc = {
      schema_version: 1,
      name: "loaded",
      version: "3.0.0",
      components: [{ id: "pg", technology: "postgres", category: "storage" as const }],
    };

    useProjectStore.getState().loadDocument(doc);

    const loaded = useProjectStore.getState().toDocument();
    expect(loaded.name).toBe("loaded");
    expect(loaded.components).toHaveLength(1);
    expect(loaded.components[0].id).toBe("pg");
  });
});

describe("projectStore — toDocument produces the canonical shape", () => {
  it("produces a document that matches the wire format", () => {
    const { setMeta, addComponent, updateComponent, addConnection, addEnvironment, toDocument } =
      useProjectStore.getState();

    setMeta({ name: "analytics", display_name: "Analytics", version: "0.1.0" });
    addComponent();
    updateComponent(0, { id: "warehouse", technology: "clickhouse", category: "warehouse" });
    addConnection({ source: "dbt", target: "warehouse", role: "writes-to" });
    addEnvironment({ name: "local", kind: "local" });

    const doc = toDocument();
    expect(doc).toEqual({
      schema_version: 1,
      name: "analytics",
      display_name: "Analytics",
      version: "0.1.0",
      components: [{ id: "warehouse", technology: "clickhouse", category: "warehouse" }],
      connections: [{ source: "dbt", target: "warehouse", role: "writes-to" }],
      environments: [{ name: "local", kind: "local" }],
    });
  });
});

describe("projectStore settings", () => {
  beforeEach(() => {
    useProjectStore.getState().reset();
    useProjectStore.getState().addComponent();
  });

  const settings = () => useProjectStore.getState().project.components[0].settings;

  it("sets and removes one key, dropping an emptied settings object", () => {
    useProjectStore.getState().setComponentSetting(0, "threads", 8);
    useProjectStore.getState().setComponentSetting(0, "target", "ci");
    expect(settings()).toEqual({ threads: 8, target: "ci" });

    useProjectStore.getState().setComponentSetting(0, "threads", undefined);
    expect(settings()).toEqual({ target: "ci" });
    useProjectStore.getState().setComponentSetting(0, "target", undefined);
    expect(settings()).toBeUndefined();
    expect("settings" in useProjectStore.getState().project.components[0]).toBe(false);
  });

  it("replaces settings wholesale, and an empty object removes them", () => {
    useProjectStore.getState().setComponentSettings(0, { a: 1 });
    expect(settings()).toEqual({ a: 1 });
    useProjectStore.getState().setComponentSettings(0, {});
    expect(settings()).toBeUndefined();
    useProjectStore.getState().setComponentSettings(0, { a: 1 });
    useProjectStore.getState().setComponentSettings(0, undefined);
    expect(settings()).toBeUndefined();
  });

  it("ignores an index with no component", () => {
    const before = useProjectStore.getState().project;
    useProjectStore.getState().setComponentSetting(5, "a", 1);
    useProjectStore.getState().setComponentSettings(5, { a: 1 });
    expect(useProjectStore.getState().project).toBe(before);
  });
});

describe("projectStore and the Canvas (ADR-0019)", () => {
  const store = () => useProjectStore.getState();
  const project = () => store().project;

  beforeEach(() => {
    store().reset();
    store().setMeta({ name: "a" });
    store().addComponent();
    store().addComponent();
    store().updateComponent(0, { id: "ingest" });
    store().updateComponent(1, { id: "db" });
    store().addConnection({ source: "ingest", target: "db", role: "writes-to" });
  });

  it("setPosition writes a versioned layout block, and ignores an unknown id", () => {
    store().setPosition("db", { x: 10, y: 20 });
    expect(project().metadata).toEqual({
      canvas: { version: 1, positions: { db: { x: 10, y: 20 } } },
    });
    const before = project();
    store().setPosition("ghost", { x: 1, y: 1 });
    expect(project()).toBe(before);
  });

  it("renaming a component carries its connections and position along", () => {
    store().setPosition("db", { x: 10, y: 20 });
    store().updateComponent(1, { id: "warehouse" });
    expect(project().connections).toEqual([
      { source: "ingest", target: "warehouse", role: "writes-to" },
    ]);
    expect(project().metadata).toEqual({
      canvas: { version: 1, positions: { warehouse: { x: 10, y: 20 } } },
    });
  });

  it("clearing an id and retyping it keeps connections and position throughout", () => {
    store().setPosition("db", { x: 10, y: 20 });
    store().updateComponent(1, { id: "" });
    store().updateComponent(1, { id: "w" });
    expect(project().connections?.[0].target).toBe("w");
    expect(project().metadata).toEqual({ canvas: { version: 1, positions: { w: { x: 10, y: 20 } } } });
  });

  it("a rename away from a duplicated id leaves the other holder's connections alone", () => {
    store().addComponent();
    store().updateComponent(2, { id: "db" });
    store().updateComponent(2, { id: "other" });
    expect(project().connections?.[0].target).toBe("db");
  });

  it("a rename that does not touch the id changes no connection", () => {
    store().updateComponent(1, { technology: "postgres" });
    expect(project().connections?.[0].target).toBe("db");
  });

  it("removing a component removes its connections and its position", () => {
    store().setPosition("db", { x: 1, y: 1 });
    store().setPosition("ingest", { x: 2, y: 2 });
    store().removeComponent(1);
    expect(project().components.map((c) => c.id)).toEqual(["ingest"]);
    expect(project().connections).toEqual([]);
    expect(project().metadata).toEqual({
      canvas: { version: 1, positions: { ingest: { x: 2, y: 2 } } },
    });
  });

  it("removing one of two components with the same id keeps the shared connections", () => {
    store().addComponent();
    store().updateComponent(2, { id: "db" });
    store().removeComponent(2);
    expect(project().connections).toHaveLength(1);
  });

  it("removing an index with no component is a no-op", () => {
    const before = project();
    store().removeComponent(9);
    expect(project()).toBe(before);
  });

  it("a layout block of an unknown version is left alone by removes and renames", () => {
    const foreign = { canvas: { version: 99, anything: true } };
    store().loadDocument({ ...project(), metadata: foreign });
    store().removeComponent(1);
    store().updateComponent(0, { id: "renamed" });
    expect(project().metadata).toEqual(foreign);
  });
});
