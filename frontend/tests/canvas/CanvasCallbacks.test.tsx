/**
 * CanvasView's translation of React Flow events into projectStore actions.
 *
 * React Flow is replaced by a stub that captures the props CanvasView gives it,
 * so each callback can be invoked with exactly the change objects React Flow
 * would send - including drags and pointer connections, which jsdom cannot
 * perform (ADR-0020).
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactFlowProps } from "@xyflow/react";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { useTechnologyStore } from "../../src/state/technologyStore";

let flow: ReactFlowProps;

vi.mock("@xyflow/react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@xyflow/react")>();
  return {
    ...actual,
    ReactFlow: (props: ReactFlowProps) => {
      flow = props;
      return <div data-testid="flow" />;
    },
    Background: () => null,
    Controls: () => null,
  };
});

const { CanvasView } = await import("../../src/canvas/CanvasView");

function seed() {
  const s = useProjectStore.getState();
  s.setMeta({ name: "analytics" });
  s.addComponent();
  s.addComponent();
  s.updateComponent(0, { id: "ingest", technology: "kafka", category: "streaming" });
  s.updateComponent(1, { id: "db", technology: "postgres", category: "storage" });
  s.addConnection({ source: "ingest", target: "db", role: "writes-to" });
}

const project = () => useProjectStore.getState().project;
const nodesChange = (changes: unknown[]) =>
  act(() => flow.onNodesChange!(changes as Parameters<NonNullable<ReactFlowProps["onNodesChange"]>>[0]));
const edgesChange = (changes: unknown[]) =>
  act(() => flow.onEdgesChange!(changes as Parameters<NonNullable<ReactFlowProps["onEdgesChange"]>>[0]));
const connect = (source: string, target: string) =>
  act(() => flow.onConnect!({ source, target, sourceHandle: null, targetHandle: null }));

beforeEach(() => {
  globalThis.fetch = vi.fn(() =>
    Promise.resolve(new Response(JSON.stringify({ technologies: [] }), { status: 200 })),
  ) as unknown as typeof fetch;
  useProjectStore.getState().reset();
  useValidationStore.getState().clear();
  useTechnologyStore.getState().reset();
  seed();
  render(
    <MemoryRouter>
      <CanvasView />
    </MemoryRouter>,
  );
});

describe("dragging", () => {
  it("follows the pointer locally, and writes the draft only on drop", () => {
    const before = project();
    nodesChange([{ type: "position", id: "c1", position: { x: 50, y: 60 }, dragging: true }]);
    expect(project()).toBe(before);
    expect(flow.nodes?.[1].position).toEqual({ x: 50, y: 60 });

    nodesChange([{ type: "position", id: "c1", dragging: false }]);
    expect(project().metadata).toEqual({
      canvas: { version: 1, positions: { db: { x: 50, y: 60 } } },
    });
    expect(flow.nodes?.[1].position).toEqual({ x: 50, y: 60 });
  });

  it("a keyboard move arrives with a position and no drag, and is written at once", () => {
    nodesChange([{ type: "position", id: "c0", position: { x: 5, y: 5 }, dragging: false }]);
    expect(project().metadata).toEqual({
      canvas: { version: 1, positions: { ingest: { x: 5, y: 5 } } },
    });
  });

  it("ignores a drop with no known position, and dimension changes", () => {
    const before = project();
    nodesChange([
      { type: "position", id: "c1", dragging: false },
      { type: "dimensions", id: "c1", dimensions: { width: 10, height: 10 } },
    ]);
    expect(project()).toBe(before);
  });
});

describe("connecting by pointer", () => {
  it("adds a depends-on connection between the components and selects it", () => {
    connect("c1", "c0");
    expect(project().connections?.[1]).toEqual({ source: "db", target: "ingest", role: "depends-on" });
    expect(screen.getByRole("heading", { name: "Connection db → ingest" })).toBeInTheDocument();
  });

  it("refuses what the core cannot represent, and says why", () => {
    connect("c0", "c0");
    expect(project().connections).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("cannot connect to itself");

    act(() => useProjectStore.getState().updateConnection(0, { role: "depends-on" }));
    connect("c0", "c1");
    expect(project().connections).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("already depends-on");
  });

  it("asks for ids before connecting unnamed components", () => {
    act(() => useProjectStore.getState().addComponent());
    connect("c0", "c2");
    expect(project().connections).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("Give both components an ID");

    act(() => useProjectStore.getState().updateComponent(2, { id: "bi" }));
    connect("c0", "c2");
    expect(screen.getByRole("status")).toHaveTextContent("");
  });
});

describe("selection and removal", () => {
  it("selecting and deselecting a node drives the panel", () => {
    nodesChange([{ type: "select", id: "c1", selected: true }]);
    expect(screen.getByRole("heading", { name: "Component db" })).toBeInTheDocument();
    expect(flow.nodes?.[1].selected).toBe(true);

    nodesChange([{ type: "select", id: "c0", selected: false }]);
    expect(screen.getByRole("heading", { name: "Component db" })).toBeInTheDocument();

    nodesChange([{ type: "select", id: "c1", selected: false }]);
    expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument();
  });

  it("a deselect and a select in one batch lands on the new selection", () => {
    nodesChange([{ type: "select", id: "c1", selected: true }]);
    nodesChange([
      { type: "select", id: "c0", selected: true },
      { type: "select", id: "c1", selected: false },
    ]);
    expect(screen.getByRole("heading", { name: "Component ingest" })).toBeInTheDocument();
  });

  it("selecting and deselecting an edge drives the panel", () => {
    edgesChange([{ type: "select", id: "e0", selected: true }]);
    expect(screen.getByRole("heading", { name: "Connection ingest → db" })).toBeInTheDocument();
    edgesChange([{ type: "select", id: "e9", selected: false }]);
    expect(screen.getByRole("heading", { name: "Connection ingest → db" })).toBeInTheDocument();
    edgesChange([{ type: "select", id: "e0", selected: false }]);
    expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument();
  });

  it("removing several nodes removes the right components, highest index first", () => {
    act(() => {
      useProjectStore.getState().addComponent();
      useProjectStore.getState().updateComponent(2, { id: "bi", category: "visualization" });
    });
    nodesChange([
      { type: "remove", id: "c0" },
      { type: "remove", id: "c2" },
      { type: "remove", id: "not-a-node" },
    ]);
    expect(project().components.map((c) => c.id)).toEqual(["db"]);
    expect(project().connections).toEqual([]);
  });

  it("removing an edge removes the connection and clears the selection", () => {
    edgesChange([{ type: "select", id: "e0", selected: true }]);
    edgesChange([{ type: "remove", id: "e0" }]);
    expect(project().connections).toEqual([]);
    expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument();
  });
});
