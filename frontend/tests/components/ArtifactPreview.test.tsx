import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ArtifactPreview } from "../../src/components/ArtifactPreview";

const COMPOSE = "services:\n  warehouse:\n    image: postgres:16\n";

describe("ArtifactPreview", () => {
  it("renders nothing before a run", () => {
    const { container } = render(
      <ArtifactPreview artifacts={{}} problems={[]} refusal={null} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("shows each artifact by path, with its content", () => {
    render(
      <ArtifactPreview
        artifacts={{ "docker-compose.yml": COMPOSE }}
        problems={[]}
        refusal={null}
      />,
    );
    expect(screen.getByLabelText("Generated docker-compose.yml")).toHaveTextContent(
      "image: postgres:16",
    );
  });

  it("offers a download named after the file", () => {
    render(
      <ArtifactPreview
        artifacts={{ "docker-compose.yml": COMPOSE }}
        problems={[]}
        refusal={null}
      />,
    );
    const link = screen.getByRole("link", { name: "Download" });
    expect(link).toHaveAttribute("download", "docker-compose.yml");
    expect(link.getAttribute("href")).toContain(encodeURIComponent("postgres:16"));
  });

  it("distinguishes a broken project from a missing template", () => {
    // Same 422 on the wire; different fixes, so the user must be told which.
    const { unmount } = render(
      <ArtifactPreview
        artifacts={{}}
        problems={[]}
        refusal={{ kind: "validation_failed", message: "Cannot generate ... errors." }}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(/the project has errors/i);
    unmount();

    render(
      <ArtifactPreview
        artifacts={{}}
        problems={[]}
        refusal={{ kind: "nothing_generated", message: "no plugin had a template" }}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(/no plugin had a template/i);
  });

  it("reports a partial success as one", () => {
    render(
      <ArtifactPreview
        artifacts={{ "docker-compose.yml": COMPOSE }}
        problems={[{ component_id: "odd", message: "no template for 'x'" }]}
        refusal={null}
      />,
    );
    expect(screen.getByText(/1 component\(s\) did not render/)).toBeInTheDocument();
    expect(screen.getByText(/no template for 'x'/)).toBeInTheDocument();
  });

  it("labels a project-level problem rather than showing a blank id", () => {
    render(
      <ArtifactPreview
        artifacts={{ "a.yml": "x" }}
        problems={[{ component_id: null, message: "nothing generated" }]}
        refusal={null}
      />,
    );
    expect(screen.getByText("(project)")).toBeInTheDocument();
  });
});
