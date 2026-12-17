import { describe, it, expect, beforeEach, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { AppLayout } from "../src/AppLayout";
import { useProjectStore } from "../src/state/projectStore";
import { useValidationStore } from "../src/state/validationStore";

function renderWithRouter(initialPath: string = "/wizard") {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/wizard" element={<div>wizard view</div>} />
          <Route path="/canvas" element={<div>canvas view</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  useProjectStore.getState().reset();
  useValidationStore.getState().clear();
});

describe("AppLayout", () => {
  it("switches between the Wizard and the Canvas, marking the current view", async () => {
    renderWithRouter();
    const nav = screen.getByRole("navigation", { name: "Views" });
    expect(nav).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wizard" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("wizard view")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("link", { name: "Canvas" }));

    expect(screen.getByText("canvas view")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Canvas" })).toHaveAttribute("aria-current", "page");
  });

  it("validates on edit in either view - the hook is mounted here", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn((_url: string) =>
      Promise.resolve(
        new Response(JSON.stringify({ project: "a", valid: true, summary: "ok", issues: [] }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    try {
      renderWithRouter("/canvas");
      act(() => {
        useProjectStore.getState().setMeta({ name: "analytics" });
        useProjectStore.getState().addComponent();
      });
      await act(async () => {
        vi.advanceTimersByTime(1000);
      });
      expect(fetchMock).toHaveBeenCalledWith("/v1/validate", expect.anything());
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("AppLayout validation status", () => {
  it("starts as not validated yet, in a polite live region", () => {
    useValidationStore.getState().clear();
    renderWithRouter();
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Not validated yet");
    expect(status).toHaveAttribute("aria-live", "polite");
  });

  it("follows the validation store through every state", () => {
    useValidationStore.getState().clear();
    renderWithRouter("/canvas");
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
    expect(status().className).toContain("app__status--issues");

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
    expect(status().className).toContain("app__status--ok");

    act(() => useValidationStore.setState({ error: new Error("down") as never }));
    expect(status()).toHaveTextContent("Could not validate");
  });
});
