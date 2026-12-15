import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { WizardLayout } from "../../src/wizard/WizardLayout";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";
import { act } from "@testing-library/react";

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

describe("WizardLayout validation status", () => {
  it("starts as not validated yet, in a polite live region", () => {
    useValidationStore.getState().clear();
    renderWithRouter();
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Not validated yet");
    expect(status).toHaveAttribute("aria-live", "polite");
  });

  it("follows the validation store through every state", () => {
    useValidationStore.getState().clear();
    renderWithRouter("/wizard/components");
    const status = () => screen.getByRole("status");

    act(() => useValidationStore.setState({ loading: true }));
    expect(status()).toHaveTextContent("Checking…");

    act(() =>
      useValidationStore.setState({
        loading: false,
        report: { project: "a", valid: true, summary: "no issues", issues: [] },
      }),
    );
    expect(status()).toHaveTextContent("✓ No issues");

    act(() =>
      useValidationStore.setState({
        report: {
          project: "a",
          valid: false,
          summary: "1 error",
          issues: [
            { rule: "r", severity: "error", message: "m", remedy: "", components: [], path: "" },
          ],
        },
      }),
    );
    expect(status()).toHaveTextContent("1 error");
    expect(status().className).toContain("wizard__status--issues");

    act(() =>
      useValidationStore.setState({
        report: {
          project: "a",
          valid: true,
          summary: "1 warning",
          issues: [
            { rule: "r", severity: "warning", message: "m", remedy: "", components: [], path: "" },
          ],
        },
      }),
    );
    expect(status().className).toContain("wizard__status--ok");

    act(() => useValidationStore.setState({ error: new Error("down") as never }));
    expect(status()).toHaveTextContent("Could not validate");
  });
});
