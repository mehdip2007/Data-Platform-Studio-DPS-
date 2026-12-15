/**
 * The wizard chrome — step navigation, a progress indicator, and prev/next.
 *
 * Accessibility (ADR-0014, WCAG 2.1 AA):
 * - The step list is a <nav> with an accessible name.
 * - The current step is marked aria-current="step".
 * - Prev/Next are real buttons, keyboard-focusable.
 * - The live issue count is a polite live region, so a screen reader hears the
 *   result of validate-on-edit without focus moving.
 *
 * Validate-on-edit is mounted here, once, so it runs whichever step is showing.
 */

import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { STEPS } from "./steps";
import { useAutoValidate } from "../state/useAutoValidate";
import { useValidationStore } from "../state/validationStore";

export function WizardLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  useAutoValidate();

  // Determine the current step from the URL.
  const segment = location.pathname.replace(/^\//, "").replace(/^wizard\/?/, "");
  const currentIndex = Math.max(
    0,
    STEPS.findIndex((s) => s.path === segment),
  );
  const prevStep = currentIndex > 0 ? STEPS[currentIndex - 1] : null;
  const nextStep = currentIndex < STEPS.length - 1 ? STEPS[currentIndex + 1] : null;

  return (
    <div className="wizard">
      <header className="wizard__header">
        <h1>DPS Wizard</h1>
        <ValidationStatus />
      </header>

      <nav className="wizard__steps" aria-label="Wizard steps">
        <ol>
          {STEPS.map((step, i) => {
            const path = step.path ? `/wizard/${step.path}` : "/wizard";
            const isCurrent = i === currentIndex;
            return (
              <li key={step.path}>
                <Link
                  to={path}
                  aria-current={isCurrent ? "step" : undefined}
                  className={isCurrent ? "wizard__step--current" : undefined}
                >
                  <span className="wizard__step-number">{i + 1}</span>
                  <span className="wizard__step-label">{step.label}</span>
                </Link>
              </li>
            );
          })}
        </ol>
      </nav>

      <main className="wizard__content">
        <Outlet />
      </main>

      <footer className="wizard__nav">
        {prevStep ? (
          <button
            type="button"
            onClick={() => navigate(prevStep.path ? `/wizard/${prevStep.path}` : "/wizard")}
          >
            ← {prevStep.label}
          </button>
        ) : (
          <span />
        )}
        {nextStep ? (
          <button
            type="button"
            onClick={() => navigate(`/wizard/${nextStep.path}`)}
          >
            {nextStep.label} →
          </button>
        ) : null}
      </footer>
    </div>
  );
}

/** The issue count from the latest validation, on every step. */
function ValidationStatus() {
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
    <p className={`wizard__status wizard__status--${tone}`} role="status" aria-live="polite">
      {text}
    </p>
  );
}
