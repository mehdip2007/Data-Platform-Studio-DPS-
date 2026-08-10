import { describe, it, expect } from "vitest";
import { STEPS, STEP_INDEX } from "../../src/wizard/steps";

describe("steps", () => {
  it("defines five steps in order", () => {
    expect(STEPS).toHaveLength(5);
    expect(STEPS.map((s) => s.label)).toEqual([
      "Project",
      "Components",
      "Connections",
      "Environments",
      "Review",
    ]);
  });

  it("STEP_INDEX maps paths to their position", () => {
    expect(STEP_INDEX[""]).toBe(0);
    expect(STEP_INDEX["components"]).toBe(1);
    expect(STEP_INDEX["review"]).toBe(4);
  });
});
