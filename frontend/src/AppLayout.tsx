/**
 * The chrome shared by both views: the title, the Wizard / Canvas switch, and
 * the live validation status (ADR-0020).
 *
 * The Wizard and the Canvas are two views of one draft, so what is *about* the
 * draft lives here, once: validate-on-edit is mounted here, and the issue count
 * follows the user whichever view they are in.
 *
 * Accessibility (WCAG 2.1 AA):
 * - The view switch is a <nav> with an accessible name; the current view is
 *   marked aria-current="page".
 * - The status is a polite live region, so a screen reader hears the result of
 *   validate-on-edit without focus moving.
 */

import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAutoValidate } from "./state/useAutoValidate";
import { useValidationStore } from "./state/validationStore";

const VIEWS = [
  { to: "/wizard", label: "Wizard" },
  { to: "/canvas", label: "Canvas" },
] as const;

export function AppLayout() {
  useAutoValidate();
  const wide = useLocation().pathname.startsWith("/canvas");

  return (
    <div className={wide ? "app app--wide" : "app"}>
      <header className="app__header">
        <h1>DPS</h1>
        <nav className="app__views" aria-label="Views">
          <ul>
            {VIEWS.map((view) => (
              <li key={view.to}>
                <NavLink to={view.to}>{view.label}</NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <ValidationStatus />
      </header>
      <Outlet />
    </div>
  );
}

/** The issue count from the latest validation, in either view. */
export function ValidationStatus() {
  const report = useValidationStore((s) => s.report);
  const loading = useValidationStore((s) => s.loading);
  const error = useValidationStore((s) => s.error);

  let text: string;
  let tone: "ok" | "issues" | "idle";
  if (error) {
    text = "Could not validate";
    tone = "idle";
  } else if (loading) {
    text = "Checking…";
    tone = "idle";
  } else if (report === null) {
    text = "Not validated yet";
    tone = "idle";
  } else if (report.issues.length === 0) {
    text = "✓ No issues";
    tone = "ok";
  } else {
    text = report.summary;
    tone = report.valid ? "ok" : "issues";
  }

  return (
    <p className={`app__status app__status--${tone}`} role="status" aria-live="polite">
      {text}
    </p>
  );
}
