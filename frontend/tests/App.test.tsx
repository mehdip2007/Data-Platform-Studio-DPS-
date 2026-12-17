import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/App";
import { useProjectStore } from "../src/state/projectStore";

function renderApp(path: string = "/wizard") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("App routing", () => {
  it("redirects / to /wizard", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );
    // ProjectMetaStep renders a "Name" label
    expect(screen.getByText("Name")).toBeInTheDocument();
  });

  it("renders the wizard with step navigation", () => {
    renderApp();
    expect(screen.getByRole("heading", { level: 1, name: "DPS" })).toBeInTheDocument();
    expect(screen.getByText("Project")).toBeInTheDocument();
  });

  it("renders the components step at /wizard/components", () => {
    renderApp("/wizard/components");
    // The ComponentsStep heading is an <h2>, while the nav link is a <span>
    expect(screen.getByRole("heading", { level: 2, name: "Components" })).toBeInTheDocument();
  });

  it("lazy-loads the Canvas at /canvas, over the same draft", async () => {
    useProjectStore.getState().reset();
    renderApp("/canvas");
    expect(await screen.findByRole("button", { name: "+ Add component" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Canvas" })).toHaveAttribute("aria-current", "page");
  });
});

useProjectStore.getState().reset();
