import { Routes, Route, Navigate } from "react-router-dom";
import { WizardLayout } from "./wizard/WizardLayout";
import { ProjectMetaStep } from "./wizard/steps/ProjectMetaStep";
import { ComponentsStep } from "./wizard/steps/ComponentsStep";
import { ConnectionsStep } from "./wizard/steps/ConnectionsStep";
import { EnvironmentsStep } from "./wizard/steps/EnvironmentsStep";
import { ReviewStep } from "./wizard/steps/ReviewStep";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/wizard" replace />} />
      <Route path="/wizard" element={<WizardLayout />}>
        <Route index element={<ProjectMetaStep />} />
        <Route path="components" element={<ComponentsStep />} />
        <Route path="connections" element={<ConnectionsStep />} />
        <Route path="environments" element={<EnvironmentsStep />} />
        <Route path="review" element={<ReviewStep />} />
      </Route>
    </Routes>
  );
}
