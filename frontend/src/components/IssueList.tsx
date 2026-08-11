/**
 * A list of validation issues, grouped by severity (errors first, then warnings,
 * then infos). Shows a summary count above each group.
 */

import type { Issue } from "../api/client";
import { IssueCard } from "./IssueCard";

interface IssueListProps {
  issues: Issue[];
}

const SEVERITY_ORDER: Issue["severity"][] = ["error", "warning", "info"];

export function IssueList({ issues }: IssueListProps) {
  if (issues.length === 0) {
    return (
      <p className="issue-list__empty">No issues. The project is clean.</p>
    );
  }

  return (
    <div className="issue-list">
      {SEVERITY_ORDER.map((severity) => {
        const group = issues.filter((i) => i.severity === severity);
        if (group.length === 0) return null;
        return (
          <section key={severity} className={`issue-list__group issue-list__group--${severity}`}>
            <h4 className="issue-list__group-title">
              {severity === "error" ? "Errors" : severity === "warning" ? "Warnings" : "Info"}{" "}
              ({group.length})
            </h4>
            {group.map((issue, i) => (
              <IssueCard key={`${issue.rule}-${i}`} issue={issue} />
            ))}
          </section>
        );
      })}
    </div>
  );
}
