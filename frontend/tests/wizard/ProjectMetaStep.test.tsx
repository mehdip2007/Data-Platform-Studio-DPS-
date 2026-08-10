import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ProjectMetaStep } from "../../src/wizard/steps/ProjectMetaStep";
import { useProjectStore } from "../../src/state/projectStore";

function renderStep() {
  return render(
    <MemoryRouter>
      <ProjectMetaStep />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
});

describe("ProjectMetaStep", () => {
  it("renders four labeled fields", () => {
    renderStep();
    expect(screen.getByText("Name")).toBeInTheDocument();
    expect(screen.getByText("Display name")).toBeInTheDocument();
    expect(screen.getByText("Version")).toBeInTheDocument();
    expect(screen.getByText("Description")).toBeInTheDocument();
  });

  it("updates the store when typing in the name field", async () => {
    const user = userEvent.setup();
    renderStep();

    const input = screen.getByPlaceholderText("e.g. analytics-platform");
    await user.type(input, "my-platform");

    expect(useProjectStore.getState().project.name).toBe("my-platform");
  });

  it("shows a required error when name is empty", () => {
    renderStep();
    expect(screen.getByText("A name is required")).toBeInTheDocument();
  });
});
