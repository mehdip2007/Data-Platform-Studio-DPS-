/**
 * One validation issue, rendered as four separate fields.
 *
 * PRODUCT.md: "Diagnostics explain why. Every issue carries what is wrong,
 * why it matters, and what to do, as three separate fields rather than one
 * paragraph." The rule id is the fourth — a code chip that names the exact rule.
 *
 * Severity is color-coded: error = red, warning = amber, info = blue.
 * The severity label is rendered as text (not just color) so it is legible
 * without seeing the color (WCAG 2.1 AA — ADR-0014).
 */

import type { Issue } from "../api/client";

interface IssueCardProps {
  issue: Issue;
}

const severityClass: Record<Issue["severity"], string> = {
  error: "issue--error",
  warning: "issue--warning",
  info: "issue--info",
};

const severityLabel: Record<Issue["severity"], string> = {
  error: "ERROR",
  warning: "WARNING",
  info: "INFO",
};

export function IssueCard({ issue }: IssueCardProps) {
  return (
    <article className={`issue ${severityClass[issue.severity]}`}>
      <div className="issue__header">
        <code className="issue__rule">{issue.rule}</code>
        <span className={`issue__severity ${severityClass[issue.severity]}`}>
          {severityLabel[issue.severity]}
        </span>
      </div>
      <p className="issue__message">{issue.message}</p>
      {issue.remedy ? (
        <p className="issue__remedy">
          <strong>Fix:</strong> {issue.remedy}
        </p>
      ) : null}
      {issue.components.length > 0 ? (
        <p className="issue__components">
          <span className="issue__components-label">Components:</span>{" "}
          {issue.components.join(", ")}
        </p>
      ) : null}
    </article>
  );
}
