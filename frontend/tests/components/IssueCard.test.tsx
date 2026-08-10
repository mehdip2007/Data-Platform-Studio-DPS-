import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { IssueCard } from "../../src/components/IssueCard";
import type { Issue } from "../../src/api/client";

function makeIssue(overrides: Partial<Issue> = {}): Issue {
  return {
    rule: "technology.unknown",
    severity: "error",
    message: "no plugin provides technology 'clickhouse'",
    remedy: "Install the 'clickhouse' plugin",
    components: ["warehouse"],
    path: "",
    ...overrides,
  };
}

describe("IssueCard", () => {
  it("renders all four fields separately", () => {
    render(<IssueCard issue={makeIssue()} />);

    // rule as a code chip
    expect(screen.getByText("technology.unknown")).toBeInTheDocument();
    // severity as a label
    expect(screen.getByText("ERROR")).toBeInTheDocument();
    // message
    expect(
      screen.getByText("no plugin provides technology 'clickhouse'"),
    ).toBeInTheDocument();
    // remedy with a "Fix:" prefix
    expect(screen.getByText(/Install the 'clickhouse' plugin/)).toBeInTheDocument();
  });

  it("renders the severity label for each level", () => {
    const { rerender } = render(<IssueCard issue={makeIssue({ severity: "error" })} />);
    expect(screen.getByText("ERROR")).toBeInTheDocument();

    rerender(<IssueCard issue={makeIssue({ severity: "warning" })} />);
    expect(screen.getByText("WARNING")).toBeInTheDocument();

    rerender(<IssueCard issue={makeIssue({ severity: "info" })} />);
    expect(screen.getByText("INFO")).toBeInTheDocument();
  });

  it("applies the correct severity class", () => {
    const { container } = render(<IssueCard issue={makeIssue({ severity: "warning" })} />);
    const article = container.querySelector(".issue");
    expect(article?.classList.contains("issue--warning")).toBe(true);
  });

  it("lists the affected components", () => {
    render(<IssueCard issue={makeIssue({ components: ["warehouse", "dbt"] })} />);
    expect(screen.getByText(/warehouse, dbt/)).toBeInTheDocument();
  });

  it("omits the remedy section when there is no remedy", () => {
    render(<IssueCard issue={makeIssue({ remedy: "" })} />);
    expect(screen.queryByText(/^Fix:/)).not.toBeInTheDocument();
  });

  it("omits the components section when empty", () => {
    render(<IssueCard issue={makeIssue({ components: [] })} />);
    expect(screen.queryByText(/Components:/)).not.toBeInTheDocument();
  });
});
