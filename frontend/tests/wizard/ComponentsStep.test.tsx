import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ComponentsStep } from "../../src/wizard/steps/ComponentsStep";
import { useProjectStore } from "../../src/state/projectStore";
import { useTechnologyStore } from "../../src/state/technologyStore";

const POSTGRES_SCHEMA = {
  type: "object",
  properties: {
    max_connections: {
      type: "integer",
      minimum: 1,
      default: 100,
      description: "Concurrent client connections the server will accept.",
    },
    wal_level: { type: "string", enum: ["minimal", "replica", "logical"], default: "replica" },
  },
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function routeFetch(technologies: unknown[] = []) {
  const seen: string[] = [];
  globalThis.fetch = vi.fn((url: string) => {
    seen.push(url);
    if (url === "/v1/technologies") return Promise.resolve(json({ technologies }));
    if (url === "/v1/technologies/postgres") {
      return Promise.resolve(
        json({
          technology: "postgres",
          category: "storage",
          profile: "oltp",
          settings_schema: POSTGRES_SCHEMA,
        }),
      );
    }
    return Promise.resolve(
      json(
        { error: "unknown_technology", message: url, detail: { available: ["postgres"] } },
        404,
      ),
    );
  }) as unknown as typeof fetch;
  return { seen };
}

const POSTGRES = {
  technology: "postgres",
  category: "warehouse",
  profile: "oltp",
  has_settings_schema: true,
};

function renderStep() {
  return render(
    <MemoryRouter>
      <ComponentsStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  useProjectStore.getState().reset();
  useTechnologyStore.getState().reset();
});

describe("ComponentsStep", () => {
  it("shows an empty state when no components exist", () => {
    routeFetch();
    renderStep();
    expect(screen.getByText(/No components yet/i)).toBeInTheDocument();
  });

  it("adds a component when the button is clicked", async () => {
    routeFetch();
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));

    expect(useProjectStore.getState().project.components).toHaveLength(1);
    expect(screen.getByText("Component 1")).toBeInTheDocument();
  });

  it("fills in component fields, accepting a technology nobody installed", async () => {
    routeFetch();
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. warehouse"), "warehouse");
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "clickhouse");

    const component = useProjectStore.getState().project.components[0];
    expect(component.id).toBe("warehouse");
    expect(component.technology).toBe("clickhouse");
  });

  it("removes a component when the remove button is clicked", async () => {
    routeFetch();
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.click(screen.getByText("Remove"));

    expect(useProjectStore.getState().project.components).toHaveLength(0);
  });

  it("offers the installed technologies", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    const { container } = renderStep();
    await user.click(screen.getByText("+ Add component"));

    await waitFor(() => expect(container.querySelector("datalist option")).not.toBeNull());
    expect(container.querySelector("datalist option")?.getAttribute("value")).toBe("postgres");
    const input = screen.getByLabelText(/Technology/);
    expect(input.getAttribute("list")).toBe(container.querySelector("datalist")?.id);
  });

  it("says so when the server has no plugins installed", async () => {
    routeFetch([]);
    renderStep();
    expect(await screen.findByText(/No plugins are installed/)).toBeInTheDocument();
  });

  it("choosing an installed technology sets its category from the catalog", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();
    await waitFor(() => expect(useTechnologyStore.getState().installed).not.toBeNull());

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "postgres");

    expect(useProjectStore.getState().project.components[0].category).toBe("warehouse");
  });

  it("renders a settings form from the technology's schema", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "postgres");

    expect(await screen.findByLabelText("max_connections")).toBeInTheDocument();
    expect(screen.getByLabelText("wal_level")).toBeInTheDocument();
    expect(screen.getByText(/Concurrent client connections/)).toBeInTheDocument();
  });

  it("writes a setting into the draft, and an emptied one is removed", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "postgres");
    const field = await screen.findByLabelText("max_connections");

    await user.type(field, "250");
    await user.tab();
    expect(useProjectStore.getState().project.components[0].settings).toEqual({
      max_connections: 250,
    });

    await user.clear(screen.getByLabelText("max_connections"));
    await user.tab();
    expect(useProjectStore.getState().project.components[0].settings).toBeUndefined();
  });

  it("does not validate a setting itself - the server does", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "postgres");
    await user.type(await screen.findByLabelText("max_connections"), "0");
    await user.tab();

    // Below the schema's minimum, and still written: the settings.schema rule reports it.
    expect(useProjectStore.getState().project.components[0].settings).toEqual({
      max_connections: 0,
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("explains that an uninstalled technology has no settings form", async () => {
    routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "kafka");

    expect(await screen.findByText(/No installed plugin provides/)).toBeInTheDocument();
  });
});

describe("ComponentsStep requests", () => {
  it("does not ask for a schema per keystroke once the installed list is known", async () => {
    const { seen } = routeFetch([POSTGRES]);
    const user = userEvent.setup();
    renderStep();
    await waitFor(() => expect(useTechnologyStore.getState().installed).not.toBeNull());

    await user.click(screen.getByText("+ Add component"));
    await user.type(screen.getByPlaceholderText("e.g. postgres"), "postgres");
    await screen.findByLabelText("max_connections");

    const schemaRequests = seen.filter((url) => url.startsWith("/v1/technologies/"));
    expect(schemaRequests).toEqual(["/v1/technologies/postgres"]);
  });
});
