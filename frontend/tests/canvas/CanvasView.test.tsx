/**
 * The Canvas with the real React Flow, driven by keyboard and by role.
 * jsdom has no layout, so nothing here asserts a pixel position on screen.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { CanvasView } from "../../src/canvas/CanvasView";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { useTechnologyStore } from "../../src/state/technologyStore";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function seed() {
  const s = useProjectStore.getState();
  s.setMeta({ name: "analytics" });
  s.addComponent();
  s.addComponent();
  s.updateComponent(0, { id: "ingest", technology: "kafka", category: "streaming" });
  s.updateComponent(1, { id: "db", technology: "postgres", category: "storage" });
  s.addConnection({ source: "ingest", target: "db", role: "writes-to" });
}

function renderCanvas() {
  return render(
    <MemoryRouter>
      <CanvasView />
    </MemoryRouter>,
  );
}

const node = (name: RegExp) =>
  screen.getAllByLabelText(name).find((el) => el.classList.contains("react-flow__node"))!;

beforeEach(() => {
  vi.restoreAllMocks();
  globalThis.fetch = vi.fn(() => Promise.resolve(json({ technologies: [] }))) as unknown as typeof fetch;
  useProjectStore.getState().reset();
  useValidationStore.getState().clear();
  useTechnologyStore.getState().reset();
});

describe("CanvasView", () => {
  it("shows an empty state, and a panel hint, for an empty draft", () => {
    renderCanvas();
    expect(screen.getByText(/No components yet/)).toBeInTheDocument();
    expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument();
  });

  it("renders each component as a focusable node with an accessible name", () => {
    seed();
    renderCanvas();
    const db = node(/^db: postgres, storage/);
    expect(db).toHaveAttribute("tabindex", "0");
    expect(node(/^ingest: kafka, streaming/)).toBeInTheDocument();
    // Edges are drawn only once React Flow has measured the nodes' handles,
    // which jsdom cannot do; toEdges is covered in graph.test.ts.
  });

  it("shows issue counts as text, on the node and in its name", () => {
    seed();
    useValidationStore.setState({
      report: {
        project: "analytics",
        valid: false,
        summary: "1 error",
        issues: [
          { rule: "r", severity: "error", message: "Broken", remedy: "Fix it", components: ["db"], path: "" },
        ],
      },
    });
    renderCanvas();
    expect(node(/^db: postgres, storage, 1 issue$/)).toBeInTheDocument();
    expect(screen.getByText("1 issue")).toBeInTheDocument();
  });

  it("Add component adds one to the draft and opens it in the panel", async () => {
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "+ Add component" }));
    expect(useProjectStore.getState().project.components).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "Component 1" })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/^ID/), "lake");
    expect(useProjectStore.getState().project.components[0].id).toBe("lake");
  });

  it("Enter on a focused node selects it; the panel edits the same draft", async () => {
    seed();
    renderCanvas();
    act(() => node(/^db:/).focus());
    await userEvent.keyboard("{Enter}");

    const panel = screen.getByRole("complementary", { name: "Selection" });
    expect(within(panel).getByRole("heading", { name: "Component db" })).toBeInTheDocument();
    await userEvent.clear(within(panel).getByLabelText(/^Version/));
    await userEvent.type(within(panel).getByLabelText(/^Version/), "16");
    expect(useProjectStore.getState().project.components[1].version).toBe("16");
  });

  it("an arrow key moves a selected node, and the move is written to the draft", async () => {
    seed();
    renderCanvas();
    act(() => node(/^db:/).focus());
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard("{ArrowRight}");

    await waitFor(() =>
      expect(useProjectStore.getState().project.metadata).toMatchObject({
        canvas: { version: 1, positions: { db: expect.anything() } },
      }),
    );
  });

  it("Delete removes the selected node, with its connections", async () => {
    seed();
    renderCanvas();
    act(() => node(/^db:/).focus());
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard("{Delete}");

    await waitFor(() =>
      expect(useProjectStore.getState().project.components.map((c) => c.id)).toEqual(["ingest"]),
    );
    expect(useProjectStore.getState().project.connections).toEqual([]);
    expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument();
  });

  it("Connect to… adds a connection without a pointer, and refuses a duplicate", async () => {
    seed();
    renderCanvas();
    act(() => node(/^ingest:/).focus());
    await userEvent.keyboard("{Enter}");

    const connect = screen.getByRole("group", { name: "Connect to…" });
    await userEvent.selectOptions(within(connect).getByLabelText("Role"), "writes-to");
    await userEvent.click(within(connect).getByRole("button", { name: "Connect" }));
    expect(screen.getByRole("alert")).toHaveTextContent("ingest already writes-to db.");
    expect(useProjectStore.getState().project.connections).toHaveLength(1);

    await userEvent.selectOptions(within(connect).getByLabelText("Role"), "depends-on");
    await userEvent.click(within(connect).getByRole("button", { name: "Connect" }));
    expect(useProjectStore.getState().project.connections?.[1]).toEqual({
      source: "ingest",
      target: "db",
      role: "depends-on",
    });
    // The new connection is selected, ready for its role to be reviewed.
    expect(screen.getByRole("heading", { name: "Connection ingest → db" })).toBeInTheDocument();
  });

  it("asks for an id, or a second component, before offering to connect", async () => {
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "+ Add component" }));
    expect(screen.getByText(/Give this component an ID/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/^ID/), "solo");
    expect(screen.getByText(/Add another named component/)).toBeInTheDocument();
  });

  it("a selected connection's role can be changed and the connection removed", async () => {
    seed();
    renderCanvas();
    act(() => node(/^db:/).focus());
    await userEvent.keyboard("{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "ingest writes-to db" }));

    const panel = screen.getByRole("complementary", { name: "Selection" });
    await userEvent.selectOptions(within(panel).getByLabelText(/^Role/), "reads-from");
    expect(useProjectStore.getState().project.connections?.[0].role).toBe("reads-from");

    await userEvent.click(within(panel).getByRole("button", { name: "Remove connection" }));
    expect(useProjectStore.getState().project.connections).toEqual([]);
  });

  it("keeps a role it does not know selectable, rather than blanking it", async () => {
    seed();
    useProjectStore.getState().updateConnection(0, { role: "feeds" });
    renderCanvas();
    act(() => node(/^ingest:/).focus());
    await userEvent.keyboard("{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "ingest feeds db" }));
    expect(screen.getByLabelText(/^Role/)).toHaveValue("feeds");
  });

  it("the panel lists the selected component's issues, and removes it", async () => {
    seed();
    useValidationStore.setState({
      report: {
        project: "analytics",
        valid: false,
        summary: "1 error",
        issues: [
          { rule: "r", severity: "error", message: "Broken here", remedy: "Fix it", components: ["db"], path: "" },
        ],
      },
    });
    renderCanvas();
    act(() => node(/^db:/).focus());
    await userEvent.keyboard("{Enter}");
    expect(screen.getByText("Broken here")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Remove component" }));
    expect(useProjectStore.getState().project.components.map((c) => c.id)).toEqual(["ingest"]);
  });
});
