/** The wizard steps, in order. Each is a route segment. */
export interface StepDef {
  path: string;
  label: string;
}

export const STEPS: readonly StepDef[] = [
  { path: "", label: "Project" },
  { path: "components", label: "Components" },
  { path: "connections", label: "Connections" },
  { path: "environments", label: "Environments" },
  { path: "review", label: "Review" },
] as const;

export const STEP_INDEX: Record<string, number> = Object.fromEntries(
  STEPS.map((s, i) => [s.path, i]),
);
