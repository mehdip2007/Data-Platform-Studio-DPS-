import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { WizardLayout } from "../../src/wizard/WizardLayout";
import { useProjectStore } from "../../src/state/projectStore";

function renderWithRouter(initialPath: string = "/wizard") {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route path="/wizard" element={<WizardLayout />}>
          <Route index element={<div>meta step</div>} />
          <Route path="components" element={<div>components step</div>} />
          <Route path="review" element={<div>review step</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("WizardLayout", () => {
  it("renders all five step links", () => {
    renderWithRouter();
    expect(screen.getByText("Project")).toBeInTheDocument();
    expect(screen.getByText("Components")).toBeInTheDocument();
    expect(screen.getByText("Connections")).toBeInTheDocument();
    expect(screen.getByText("Environments")).toBeInTheDocument();
    expect(screen.getByText("Review")).toBeInTheDocument();
  });

  it("marks the current step with aria-current", () => {
    renderWithRouter("/wizard/components");
    const currentLink = screen.getByText("Components").closest("a");
    expect(currentLink?.getAttribute("aria-current")).toBe("step");
  });

  it("navigates to the next step when Next is clicked", async () => {
    const user = userEvent.setup();
    renderWithRouter("/wizard");

    expect(screen.getByText("meta step")).toBeInTheDocument();

    const nextButton = screen.getByText(/Components →/);
    await user.click(nextButton);

    expect(screen.getByText("components step")).toBeInTheDocument();
  });

  it("hides Prev on the first step", () => {
    render(
      <MemoryRouter initialEntries={["/wizard"]}>
        <Routes>
          <Route path="/wizard" element={<WizardLayout />}>
            <Route index element={<div>meta</div>} />
            <Route path="review" element={<div>review</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    // First step: footer has only one button (Next), plus the empty span for prev
    const footer = document.querySelector(".wizard__nav");
    const buttons = footer?.querySelectorAll("button");
    expect(buttons).toHaveLength(1);
  });

  it("hides Next on the last step", () => {
    render(
      <MemoryRouter initialEntries={["/wizard/review"]}>
        <Routes>
          <Route path="/wizard" element={<WizardLayout />}>
            <Route index element={<div>meta</div>} />
            <Route path="review" element={<div>review</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    const footer = document.querySelector(".wizard__nav");
    const buttons = footer?.querySelectorAll("button");
    expect(buttons).toHaveLength(1);
  });
});

// Ensure store isolation
useProjectStore.getState().reset();

