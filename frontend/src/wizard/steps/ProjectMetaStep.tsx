/** Step 1: project metadata — name, display name, description, version. */

import { useProjectStore } from "../../state/projectStore";
import { TextField, TextAreaField } from "../../components/Field";

export function ProjectMetaStep() {
  const project = useProjectStore((s) => s.project);
  const setMeta = useProjectStore((s) => s.setMeta);

  return (
    <fieldset className="step">
      <legend>Project metadata</legend>
      <p className="step__help">
        Give your data platform a name. This is the identifier DPS uses throughout — in
        validation, generation, and storage. The version is yours to change whenever you like.
      </p>

      <TextField
        label="Name"
        value={project.name}
        onChange={(v) => setMeta({ name: v })}
        required
        placeholder="e.g. analytics-platform"
        error={project.name.trim() === "" ? "A name is required" : undefined}
      />

      <TextField
        label="Display name"
        value={project.display_name ?? ""}
        onChange={(v) => setMeta({ display_name: v })}
        placeholder="e.g. Analytics Platform"
      />

      <TextField
        label="Version"
        value={project.version}
        onChange={(v) => setMeta({ version: v })}
        required
        placeholder="e.g. 0.1.0"
      />

      <TextAreaField
        label="Description"
        value={project.description ?? ""}
        onChange={(v) => setMeta({ description: v })}
        placeholder="What does this platform do?"
      />
    </fieldset>
  );
}
