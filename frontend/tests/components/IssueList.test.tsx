import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { IssueList } from "../../src/components/IssueList";
import type { Issue } from "../../src/api/client";

function makeIssue(overrides: Partial<Issue> = {}): Issue {
  return {
    rule: "test.rule",
    severity: "error",
    message: "something is wrong",
    remedy: "fix it",
    components: [],
    path: "",
    ...overrides,
  };
}

describe("IssueList", () => {
  it("shows an empty message when there are no issues", () => {
    render(<IssueList issues={[]} />);
    expect(screen.getByText("No issues. The project is clean.")).toBeInTheDocument();
  });

  it("groups issues by severity with a count", () => {
    const issues: Issue[] = [
      makeIssue({ rule: "error.1", severity: "error" }),
      makeIssue({ rule: "error.2", severity: "error" }),
      makeIssue({ rule: "warn.1", severity: "warning" }),
    ];

    render(<IssueList issues={issues} />);

    expect(screen.getByText("Errors (2)")).toBeInTheDocument();
    expect(screen.getByText("Warnings (1)")).toBeInTheDocument();
    expect(screen.queryByText(/Info/)).not.toBeInTheDocument();
  });

  it("renders errors before warnings before infos", () => {
    const issues: Issue[] = [
      makeIssue({ rule: "info.1", severity: "info", message: "info msg" }),
      makeIssue({ rule: "error.1", severity: "error", message: "error msg" }),
      makeIssue({ rule: "warn.1", severity: "warning", message: "warn msg" }),
    ];

    const { container } = render(<IssueList issues={issues} />);
    const groups = container.querySelectorAll(".issue-list__group");
    expect(groups).toHaveLength(3);
    expect(groups[0].classList.contains("issue-list__group--error")).toBe(true);
    expect(groups[1].classList.contains("issue-list__group--warning")).toBe(true);
    expect(groups[2].classList.contains("issue-list__group--info")).toBe(true);
  });
});
