import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { EnvironmentsStep } from "../../src/wizard/steps/EnvironmentsStep";
import { useProjectStore } from "../../src/state/projectStore";

function renderStep() {
  return render(
    <MemoryRouter>
      <EnvironmentsStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
});

describe("EnvironmentsStep", () => {
  it("shows an optional empty state", () => {
    renderStep();
    expect(screen.getByText(/No environments yet/i)).toBeInTheDocument();
  });

  it("adds an environment", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add environment"));
    expect(useProjectStore.getState().project.environments).toHaveLength(1);
    expect(screen.getByText("Environment 1")).toBeInTheDocument();
  });

  it("edits the environment name", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add environment"));

    const nameInput = screen.getByPlaceholderText("e.g. local");
    await user.type(nameInput, "prod");

    expect(useProjectStore.getState().project.environments![0].name).toBe("prod");
  });

  it("parses KEY=value variables on blur", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add environment"));

    const varsInput = screen.getByPlaceholderText(/LOG_LEVEL/);
    await user.type(varsInput, "LOG_LEVEL=info");
    await user.tab(); // blur the textarea, triggering the onBlur parse

    expect(useProjectStore.getState().project.environments![0].variables).toEqual({
      LOG_LEVEL: "info",
    });
  });

  it("removes an environment", async () => {
    const user = userEvent.setup();
    renderStep();

    await user.click(screen.getByText("+ Add environment"));
    expect(useProjectStore.getState().project.environments).toHaveLength(1);

    await user.click(screen.getByText("Remove"));
    expect(useProjectStore.getState().project.environments).toHaveLength(0);
  });
});
