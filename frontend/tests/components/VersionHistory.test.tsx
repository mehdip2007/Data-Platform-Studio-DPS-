import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { VersionHistory } from "../../src/components/VersionHistory";

const PROJECTS = [
  {
    name: "analytics",
    latest_version: "0.1.0",
    version_count: 3,
    last_modified: "2026-08-11T09:14:22Z",
  },
];

// Three saves, all carrying "0.1.0". Only version_number tells them apart —
// which is the whole reason both columns exist.
const VERSIONS = [
  { version_number: 3, version: "0.1.0", schema_version: 1, created_at: "2026-08-11T09:14:22Z" },
  { version_number: 2, version: "0.1.0", schema_version: 1, created_at: "2026-08-11T09:10:00Z" },
  { version_number: 1, version: "0.1.0", schema_version: 1, created_at: "2026-08-11T09:00:00Z" },
];

function renderHistory(overrides: Partial<Parameters<typeof VersionHistory>[0]> = {}) {
  const onOpen = vi.fn();
  const onLoad = vi.fn();
  render(
    <VersionHistory
      projects={PROJECTS}
      versions={[]}
      selected={null}
      loading={false}
      onOpen={onOpen}
      onLoad={onLoad}
      {...overrides}
    />,
  );
  return { onOpen, onLoad };
}

describe("VersionHistory", () => {
  it("says so when nothing is saved", () => {
    renderHistory({ projects: [] });
    expect(screen.getByText(/No saved projects yet/i)).toBeInTheDocument();
  });

  it("lists each project with its version count", () => {
    renderHistory();
    expect(screen.getByRole("button", { name: "analytics" })).toBeInTheDocument();
    expect(screen.getByText(/3 versions · latest 0\.1\.0/)).toBeInTheDocument();
  });

  it("singularises a lone version", () => {
    renderHistory({ projects: [{ ...PROJECTS[0], version_count: 1 }] });
    expect(screen.getByText(/1 version · latest/)).toBeInTheDocument();
  });

  it("opening a project reports its name", async () => {
    const { onOpen } = renderHistory();
    await userEvent.click(screen.getByRole("button", { name: "analytics" }));
    expect(onOpen).toHaveBeenCalledWith("analytics");
  });

  it("shows both numbers side by side, because they are not the same number", () => {
    renderHistory({ selected: "analytics", versions: VERSIONS });
    const rows = screen.getAllByRole("row").slice(1); // drop the header
    expect(rows).toHaveLength(3);
    // Every row says 0.1.0; the counter is what distinguishes them.
    expect(screen.getAllByText("0.1.0")).toHaveLength(3);
    expect(screen.getByRole("cell", { name: "3" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "1" })).toBeInTheDocument();
  });

  it("explains which number is unique", () => {
    renderHistory({ selected: "analytics", versions: VERSIONS });
    expect(screen.getByText(/is unique. The version string is the author/i)).toBeInTheDocument();
  });

  it("loads by version_number, never by the ambiguous string", async () => {
    const { onLoad } = renderHistory({ selected: "analytics", versions: VERSIONS });
    await userEvent.click(
      screen.getByRole("button", { name: /Load analytics version number 2/ }),
    );
    expect(onLoad).toHaveBeenCalledWith("analytics", 2);
  });

  it("marks the open project for assistive technology", () => {
    renderHistory({ selected: "analytics", versions: VERSIONS });
    expect(screen.getByRole("button", { name: "analytics" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });
});
