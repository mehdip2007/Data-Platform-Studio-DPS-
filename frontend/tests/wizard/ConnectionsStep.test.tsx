import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ConnectionsStep } from "../../src/wizard/steps/ConnectionsStep";
import { useProjectStore } from "../../src/state/projectStore";

function renderStep() {
  return render(
    <MemoryRouter>
      <ConnectionsStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
});

describe("ConnectionsStep", () => {
  it("tells the user to add components first", () => {
    renderStep();
    expect(screen.getByText(/at least two named components/i)).toBeInTheDocument();
  });

  it("enables Add once two components exist", async () => {
    const user = userEvent.setup();
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(0, { id: "spark" });
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(1, { id: "kafka" });

    renderStep();

    await user.click(screen.getByText("+ Add connection"));
    expect(useProjectStore.getState().project.connections).toHaveLength(1);
    expect(screen.getByText("Connection 1")).toBeInTheDocument();
  });

  it("removes a connection", async () => {
    const user = userEvent.setup();
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(0, { id: "a" });
    useProjectStore.getState().addComponent();
    useProjectStore.getState().updateComponent(1, { id: "b" });
    useProjectStore.getState().addConnection({ source: "a", target: "b", role: "x" });

    renderStep();

    await user.click(screen.getByText("Remove"));
    expect(useProjectStore.getState().project.connections).toHaveLength(0);
  });
});
