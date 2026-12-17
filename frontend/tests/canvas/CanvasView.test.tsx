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
import { usePersistenceStore } from "../../src/state/persistenceStore";
import { useGenerationStore } from "../../src/state/generationStore";
import { useRecommendationStore } from "../../src/state/recommendationStore";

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
  usePersistenceStore.getState().clear();
  useGenerationStore.getState().clear();
  useRecommendationStore.getState().clear();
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

describe("CanvasView - fixes, generate, save (shared with the Review step)", () => {
  const SUGGESTIONS = {
    project: "analytics",
    summary: "1 suggestion",
    suggestions: [
      { id: "s1", rule: "connection.missing", summary: "Connect ingest to db", components: ["db", "ingest"] },
    ],
    rejected: [],
  };
  const CLEAN = { project: "analytics", valid: true, summary: "no issues", issues: [] };
  const ARTIFACTS = { project: "analytics", artifacts: { "docker-compose.yml": "services: {}" }, problems: [] };

  /** The full loop: suggest, apply (deriving a document), validate, generate. */
  function loopFetch(derived?: unknown) {
    globalThis.fetch = vi.fn((url: string) => {
      if (url === "/v1/technologies") return Promise.resolve(json({ technologies: [] }));
      if (url === "/v1/recommend") return Promise.resolve(json(SUGGESTIONS));
      if (url === "/v1/recommend/apply") {
        return Promise.resolve(json({ project: derived ?? useProjectStore.getState().project }));
      }
      if (url === "/v1/validate") return Promise.resolve(json(CLEAN));
      if (url === "/v1/generate") return Promise.resolve(json(ARTIFACTS));
      return Promise.resolve(json({ error: "not_found", message: url, detail: {} }, 404));
    }) as unknown as typeof fetch;
  }

  async function selectIngest() {
    act(() => node(/^ingest:/).focus());
    await userEvent.keyboard("{Enter}");
  }

  it("offers the three actions in the panel, gated on a name and on errors", async () => {
    useProjectStore.getState().setMeta({ name: "" });
    renderCanvas();
    const panel = screen.getByRole("complementary", { name: "Selection" });
    for (const name of ["Suggest fixes", "Generate", "Save version"]) {
      expect(within(panel).getByRole("button", { name })).toBeDisabled();
    }

    act(() => useProjectStore.getState().setMeta({ name: "analytics" }));
    act(() =>
      useValidationStore.setState({
        report: {
          project: "analytics",
          valid: false,
          summary: "1 error",
          issues: [{ rule: "r", severity: "error", message: "m", remedy: "", components: [], path: "" }],
        },
      }),
    );
    expect(within(panel).getByRole("button", { name: "Suggest fixes" })).toBeEnabled();
    expect(within(panel).getByRole("button", { name: "Generate" })).toBeDisabled();
    expect(within(panel).getByRole("button", { name: "Save version" })).toBeEnabled();
    expect(within(panel).getByText(/Generate is disabled while there are errors/)).toBeInTheDocument();
  });

  it("a suggestion marks the nodes it would change while its Accept has focus", async () => {
    seed();
    loopFetch();
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));

    const accept = await screen.findByRole("button", { name: "Accept: Connect ingest to db" });
    expect(node(/^db: postgres, storage, no issues$/)).toBeInTheDocument();
    expect(screen.queryByText("in selected fix")).toBeNull();

    act(() => accept.focus());
    expect(within(node(/^db:/)).getByText("in selected fix")).toBeInTheDocument();
    expect(node(/^db: .*in the selected fix$/)).toBeInTheDocument();
    expect(within(node(/^ingest:/)).getByText("in selected fix")).toBeInTheDocument();

    act(() => accept.blur());
    expect(screen.queryByText("in selected fix")).toBeNull();
  });

  it("accepting a fix replaces the draft, re-validates and re-suggests", async () => {
    seed();
    loopFetch();
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await userEvent.click(await screen.findByRole("button", { name: "Accept: Connect ingest to db" }));

    await waitFor(() => expect(useValidationStore.getState().report?.valid).toBe(true));
    const urls = (globalThis.fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map((c) => c[0]);
    expect(urls.slice(-3)).toEqual(["/v1/recommend/apply", "/v1/validate", "/v1/recommend"]);
  });

  it("keeps the selection on the same component when an accept shifts the indices", async () => {
    seed();
    const shifted = {
      ...useProjectStore.getState().project,
      components: [
        { id: "new", technology: "airflow", category: "scheduling" },
        ...useProjectStore.getState().project.components,
      ],
    };
    loopFetch(shifted);
    renderCanvas();
    await selectIngest();
    expect(screen.getByRole("heading", { name: "Component ingest" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await userEvent.click(await screen.findByRole("button", { name: "Accept: Connect ingest to db" }));

    await waitFor(() => expect(useProjectStore.getState().project.components).toHaveLength(3));
    // Still "ingest" - which is now index 2, not 0.
    expect(screen.getByRole("heading", { name: "Component ingest" })).toBeInTheDocument();
  });

  it("drops the selection when the accepted fix removed the selected component", async () => {
    seed();
    const withoutIngest = {
      ...useProjectStore.getState().project,
      components: useProjectStore.getState().project.components.filter((c) => c.id !== "ingest"),
      connections: [],
    };
    loopFetch(withoutIngest);
    renderCanvas();
    await selectIngest();

    await userEvent.click(screen.getByRole("button", { name: "Suggest fixes" }));
    await userEvent.click(await screen.findByRole("button", { name: "Accept: Connect ingest to db" }));

    await waitFor(() => expect(screen.getByText(/Select a component or connection/)).toBeInTheDocument());
  });

  it("Generate previews the artifacts in the panel", async () => {
    seed();
    loopFetch();
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    // The heading's accessible name includes the Download link.
    expect(
      await screen.findByRole("heading", { name: /^docker-compose.yml/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download" })).toHaveAttribute(
      "download",
      "docker-compose.yml",
    );
  });

  it("Save version reports both version numbers", async () => {
    seed();
    globalThis.fetch = vi.fn((url: string) => {
      if (url === "/v1/technologies") return Promise.resolve(json({ technologies: [] }));
      return Promise.resolve(
        json(
          {
            name: "analytics",
            version_number: 3,
            version: "0.1.0",
            schema_version: 1,
            created_at: "2026-12-17T00:00:00Z",
          },
          201,
        ),
      );
    }) as unknown as typeof fetch;
    renderCanvas();
    await userEvent.click(screen.getByRole("button", { name: "Save version" }));
    expect(await screen.findByText(/as version #3/)).toBeInTheDocument();
    expect(usePersistenceStore.getState().lastSaved?.version_number).toBe(3);
  });
});

describe("CanvasView - failures and recovery in the shared panels", () => {
  const CONFLICT = {
    error: "version_conflict",
    message: "Someone else saved a newer version.",
    detail: { name: "analytics", expected: 2, actual: 5 },
  };

  function failing(overrides: Record<string, () => Response> = {}) {
    const handlers: Record<string, () => Response> = {
      "/v1/technologies": () => json({ technologies: [] }),
      ...overrides,
    };
    globalThis.fetch = vi.fn((url: string) => {
      const handler = handlers[url];
      return Promise.resolve(handler ? handler() : json({ error: "not_found", message: "no route " + url, detail: {} }, 404));
    }) as unknown as typeof fetch;
  }

  it("a failed suggest is reported in the panel, not swallowed", async () => {
    seed();
    failing({ "/v1/recommend": () => json({ error: "boom", message: "recommender fell over", detail: {} }, 500) });
    renderCanvas();
    const panel = screen.getByRole("complementary", { name: "Selection" });

    await userEvent.click(within(panel).getByRole("button", { name: "Suggest fixes" }));

    expect(await within(panel).findByRole("alert")).toHaveTextContent(/recommender fell over/);
  });

  it("a failed generate is reported, and the refusal is explained", async () => {
    seed();
    failing({ "/v1/generate": () => json({ error: "boom", message: "renderer fell over", detail: {} }, 500) });
    renderCanvas();
    const panel = screen.getByRole("complementary", { name: "Selection" });

    await userEvent.click(within(panel).getByRole("button", { name: "Generate" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent(/renderer fell over/);

    // The other kind of failure: a 422 the client turns into a refusal.
    globalThis.fetch = vi.fn((url: string) =>
      Promise.resolve(
        url === "/v1/technologies"
          ? json({ technologies: [] })
          : json(
              { error: "nothing_generated", message: "No plugin had a template.", detail: {} },
              422,
            ),
      ),
    ) as unknown as typeof fetch;
    useGenerationStore.getState().clear();
    await userEvent.click(within(panel).getByRole("button", { name: "Generate" }));
    expect(await within(panel).findByText("Nothing generated — no plugin had a template.")).toBeInTheDocument();
  });

  it("a save conflict explains itself and loads the newer version", async () => {
    seed();
    failing({ "/v1/projects": () => json(CONFLICT, 409) });
    renderCanvas();
    const panel = screen.getByRole("complementary", { name: "Selection" });

    await userEvent.click(within(panel).getByRole("button", { name: "Save version" }));
    const alert = await within(panel).findByRole("alert");
    expect(alert).toHaveTextContent(/at version #5, and you were editing #2/);
    expect(within(alert).getByRole("button", { name: "Load version #5" })).toBeInTheDocument();

    const newer = { ...useProjectStore.getState().project, version: "9.9.9" };
    globalThis.fetch = vi.fn((url: string) => {
      if (url.includes("/versions")) {
        return Promise.resolve(
          json({
            name: "analytics",
            version_number: 5,
            version: "9.9.9",
            schema_version: 1,
            created_at: "2026-12-17T00:00:00Z",
            project: newer,
          }),
        );
      }
      return Promise.resolve(json({ error: "not_found", message: url, detail: {} }, 404));
    }) as unknown as typeof fetch;

    await userEvent.click(within(alert).getByRole("button", { name: "Load version #5" }));

    await waitFor(() => expect(useProjectStore.getState().project.version).toBe("9.9.9"));
    expect(usePersistenceStore.getState().conflict).toBeNull();
  });
});
