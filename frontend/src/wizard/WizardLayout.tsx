/**
 * The wizard chrome — step navigation, a progress indicator, and prev/next.
 *
 * Accessibility (ADR-0014, WCAG 2.1 AA):
 * - The step list is a <nav> with an accessible name.
 * - The current step is marked aria-current="step".
 * - Prev/Next are real buttons, keyboard-focusable.
 *
 * The title, view switch, validation status and validate-on-edit belong to
 * `AppLayout`, which wraps both the Wizard and the Canvas.
 */

import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { STEPS } from "./steps";

export function WizardLayout() {
  const location = useLocation();
  const navigate = useNavigate();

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
      <h2 className="visually-hidden">Wizard</h2>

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

