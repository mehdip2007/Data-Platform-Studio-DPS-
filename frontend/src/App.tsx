import { lazy, Suspense } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { AppLayout } from "./AppLayout";
import { WizardLayout } from "./wizard/WizardLayout";
import { ProjectMetaStep } from "./wizard/steps/ProjectMetaStep";
import { ComponentsStep } from "./wizard/steps/ComponentsStep";
import { ConnectionsStep } from "./wizard/steps/ConnectionsStep";
import { EnvironmentsStep } from "./wizard/steps/EnvironmentsStep";
import { ReviewStep } from "./wizard/steps/ReviewStep";

// The Canvas pulls in React Flow; the Wizard should not pay for it (ADR-0020).
const CanvasView = lazy(() =>
  import("./canvas/CanvasView").then((module) => ({ default: module.CanvasView })),
);

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/wizard" replace />} />
      <Route element={<AppLayout />}>
        <Route path="/wizard" element={<WizardLayout />}>
          <Route index element={<ProjectMetaStep />} />
          <Route path="components" element={<ComponentsStep />} />
          <Route path="connections" element={<ConnectionsStep />} />
          <Route path="environments" element={<EnvironmentsStep />} />
          <Route path="review" element={<ReviewStep />} />
        </Route>
        <Route
          path="/canvas"
          element={
            <Suspense fallback={<p role="status">Loading the Canvas…</p>}>
              <CanvasView />
            </Suspense>
          }
        />
      </Route>
    </Routes>
  );
}
