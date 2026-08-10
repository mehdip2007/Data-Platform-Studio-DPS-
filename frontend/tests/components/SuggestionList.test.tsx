import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SuggestionList } from "../../src/components/SuggestionList";

const SUGGESTION = {
  id: "recommend.connect-warehouse-source:models:writes-to:warehouse",
  rule: "recommend.connect-warehouse-source",
  summary: "Connect 'models' to 'warehouse' (writes-to).",
  components: ["models", "warehouse"],
};

function renderList(overrides: Partial<Parameters<typeof SuggestionList>[0]> = {}) {
  const onAccept = vi.fn();
  render(
    <SuggestionList
      suggestions={[SUGGESTION]}
      rejected={[]}
      summary="1 suggestion"
      applying={null}
      staleId={null}
      onAccept={onAccept}
      {...overrides}
    />,
  );
  return { onAccept };
}

describe("SuggestionList", () => {
  it("says so plainly when there is nothing to fix", () => {
    renderList({ suggestions: [], rejected: [], summary: "" });
    expect(screen.getByText(/nothing here can be fixed automatically/i)).toBeInTheDocument();
  });

  it("shows the summary, the rule and the components", () => {
    renderList();
    expect(screen.getByText(SUGGESTION.summary)).toBeInTheDocument();
    expect(screen.getByText(SUGGESTION.rule)).toBeInTheDocument();
    expect(screen.getByText(/models, warehouse/)).toBeInTheDocument();
  });

  it("accepting reports the id, not the summary", async () => {
    const { onAccept } = renderList();
    await userEvent.click(screen.getByRole("button", { name: /Accept:/ }));
    expect(onAccept).toHaveBeenCalledWith(SUGGESTION.id);
  });

  it("disables every Accept while one is applying", () => {
    renderList({ applying: SUGGESTION.id });
    expect(screen.getByRole("button", { name: /Accept:/ })).toBeDisabled();
    expect(screen.getByText("Applying…")).toBeInTheDocument();
  });

  it("explains a stale suggestion instead of showing an error", () => {
    // A stale id is ordinary, not exceptional (ADR-0015) — the user gets an
    // explanation and a refreshed list, not a failure they cannot act on.
    renderList({ staleId: SUGGESTION.id });
    const notice = screen.getByRole("status");
    expect(notice).toHaveTextContent(/no longer applies/i);
    expect(notice).toHaveTextContent(/already closed/i);
  });

  it("shows held-back suggestions with the reason", () => {
    renderList({
      rejected: [{ id: "recommend.x:a:b", reason: "would introduce graph.cycle" }],
    });
    expect(screen.getByText(/1 suggestion\(s\) were held back/)).toBeInTheDocument();
    expect(screen.getByText(/would introduce graph.cycle/)).toBeInTheDocument();
  });

  it("each Accept button names its suggestion, so the label is not just 'Accept'", () => {
    renderList({
      suggestions: [SUGGESTION, { ...SUGGESTION, id: "other", summary: "Something else." }],
    });
    expect(screen.getByRole("button", { name: /Accept: Connect 'models'/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Accept: Something else/ })).toBeInTheDocument();
  });
});

describe("SuggestionList when a stale accept empties the list", () => {
  it("still explains what happened", () => {
    // Regression: the empty-state early return used to swallow the stale notice,
    // so the user saw "No suggestions" with no account of why the Accept did
    // nothing — the one moment the explanation matters most.
    render(
      <SuggestionList
        suggestions={[]}
        rejected={[]}
        summary=""
        applying={null}
        staleId="recommend.gone:a:b"
        onAccept={() => {}}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(/no longer applies/i);
    expect(screen.getByRole("status")).toHaveTextContent(/Nothing else is suggested/i);
  });
});
