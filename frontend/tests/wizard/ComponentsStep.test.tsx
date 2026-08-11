import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ComponentsStep } from "../../src/wizard/steps/ComponentsStep";
import { useProjectStore } from "../../src/state/projectStore";

function renderStep() {
  return render(
    <MemoryRouter>
      <ComponentsStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
});

describe("ComponentsStep", () => {
  it("shows an empty state when no components exist", () => {
    renderStep();
    expect(screen.getByText(/No components yet/i)).toBeInTheDocument();
  });

  it("adds a component when the button is clicked", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));

    expect(useProjectStore.getState().project.components).toHaveLength(1);
    // The component card should show with a legend.
    expect(screen.getByText("Component 1")).toBeInTheDocument();
  });

  it("fills in component fields", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));

    const idInput = screen.getByPlaceholderText("e.g. warehouse");
    const techInput = screen.getByPlaceholderText("e.g. clickhouse");

    await user.type(idInput, "warehouse");
    await user.type(techInput, "clickhouse");

    const component = useProjectStore.getState().project.components[0];
    expect(component.id).toBe("warehouse");
    expect(component.technology).toBe("clickhouse");
  });

  it("removes a component when the remove button is clicked", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add component"));
    expect(useProjectStore.getState().project.components).toHaveLength(1);

    await user.click(screen.getByText("Remove"));

    expect(useProjectStore.getState().project.components).toHaveLength(0);
  });
});
