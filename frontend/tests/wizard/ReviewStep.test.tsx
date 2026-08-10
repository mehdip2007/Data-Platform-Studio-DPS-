import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ReviewStep } from "../../src/wizard/steps/ReviewStep";
import { useProjectStore } from "../../src/state/projectStore";
import { useValidationStore } from "../../src/state/validationStore";

function renderStep() {
  return render(
    <MemoryRouter>
      <ReviewStep />
    </MemoryRouter>,
  );
}

function mockValidateResponse(valid: boolean, issues: unknown[]) {
  return vi.fn(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          project: "test",
          valid,
          summary: `${issues.length} issue(s)`,
          issues,
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    ),
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
  useValidationStore.getState().clear();
  vi.restoreAllMocks();
});

describe("ReviewStep", () => {
  it("shows the YAML preview of the current project", () => {
    useProjectStore.getState().setMeta({ name: "analytics", version: "0.1.0" });
    renderStep();

    const preview = screen.getByLabelText("Project document preview");
    expect(preview.textContent).toContain("name: analytics");
    expect(preview.textContent).toContain("version: 0.1.0");
  });

  it("disables Validate when the project has no name", () => {
    renderStep();
    expect(screen.getByText("Validate")).toBeDisabled();
  });

  it("validates and renders issues on success", async () => {
    const user = userEvent.setup();
    useProjectStore.getState().setMeta({ name: "test" });
    globalThis.fetch = mockValidateResponse(false, [
      {
        rule: "technology.unknown",
        severity: "error",
        message: "no plugin",
        remedy: "install it",
        components: ["warehouse"],
        path: "",
      },
    ]) as typeof fetch;

    renderStep();

    await user.click(screen.getByText("Validate"));

    await waitFor(
      () => {
        expect(screen.getByText("Errors (1)")).toBeInTheDocument();
      },
      { timeout: 3000 },
    );
    expect(screen.getByText("technology.unknown")).toBeInTheDocument();
  });

  it("shows a valid result when there are no errors", async () => {
    const user = userEvent.setup();
    useProjectStore.getState().setMeta({ name: "test" });
    globalThis.fetch = mockValidateResponse(true, []) as typeof fetch;

    renderStep();

    await user.click(screen.getByText("Validate"));

    await waitFor(
      () => {
        expect(screen.getByText("No issues. The project is clean.")).toBeInTheDocument();
      },
      { timeout: 3000 },
    );
  });

  it("shows a network error message when the server is unreachable", async () => {
    const user = userEvent.setup();
    useProjectStore.getState().setMeta({ name: "test" });
    globalThis.fetch = vi.fn(() =>
      Promise.reject(new TypeError("Failed to fetch")),
    ) as typeof fetch;

    renderStep();

    await user.click(screen.getByText("Validate"));

    await waitFor(() => {
      expect(screen.getByText(/Could not validate/i)).toBeInTheDocument();
    });
  });
});
