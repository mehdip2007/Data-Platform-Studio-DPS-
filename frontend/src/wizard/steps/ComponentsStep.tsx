/**
 * Step 2: components — add, edit, remove the technologies in the architecture.
 *
 * In increment 1, the structural fields (id, technology, category, version,
 * display_name, description) have dedicated inputs. Settings, volumes, ports,
 * and secrets are deferred to increment 2 (schema-driven forms need plugin
 * settings schemas the API does not expose yet).
 */

import { useProjectStore } from "../../state/projectStore";
import { TextField, TextAreaField, SelectField } from "../../components/Field";
import { stackCategories } from "../../state/projectStore";
import type { StackCategory } from "../../api/model";

export function ComponentsStep() {
  const components = useProjectStore((s) => s.project.components);
  const addComponent = useProjectStore((s) => s.addComponent);
  const updateComponent = useProjectStore((s) => s.updateComponent);
  const removeComponent = useProjectStore((s) => s.removeComponent);

  return (
    <div className="step">
      <div className="step__header">
        <h2>Components</h2>
        <button type="button" onClick={addComponent}>
          + Add component
        </button>
      </div>

      <p className="step__help">
        Each component is one technology in your architecture — a database, a message bus,
        a processing engine. The category tells DPS what role it plays.
      </p>

      {components.length === 0 ? (
        <p className="step__empty">No components yet. Click "Add component" to start.</p>
      ) : (
        components.map((component, index) => (
          <fieldset key={index} className="component-card">
            <legend>Component {index + 1}</legend>

            <TextField
              label="ID"
              value={component.id}
              onChange={(v) => updateComponent(index, { id: v })}
              required
              placeholder="e.g. warehouse"
            />

            <TextField
              label="Technology"
              value={component.technology}
              onChange={(v) => updateComponent(index, { technology: v })}
              required
              placeholder="e.g. clickhouse"
            />

            <SelectField
              label="Category"
              value={component.category}
              onChange={(v) => updateComponent(index, { category: v as StackCategory })}
              options={stackCategories}
              required
            />

            <TextField
              label="Version"
              value={component.version ?? ""}
              onChange={(v) => updateComponent(index, { version: v })}
              placeholder="e.g. 24.8"
            />

            <TextField
              label="Display name"
              value={component.display_name ?? ""}
              onChange={(v) => updateComponent(index, { display_name: v })}
              placeholder="e.g. Warehouse"
            />

            <TextAreaField
              label="Description"
              value={component.description ?? ""}
              onChange={(v) => updateComponent(index, { description: v })}
              placeholder="What does this component do?"
            />

            <button
              type="button"
              className="component-card__remove"
              onClick={() => removeComponent(index)}
            >
              Remove
            </button>
          </fieldset>
        ))
      )}
    </div>
  );
}
