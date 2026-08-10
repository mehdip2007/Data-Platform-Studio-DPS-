/**
 * Step 3: connections — directed edges between components, with a role.
 *
 * Source and target are selected from the existing component ids. The role is
 * a free string in increment 1 (e.g. "reads-from", "writes-to", "orchestrates").
 */

import { useShallow } from "zustand/react/shallow";
import { useProjectStore } from "../../state/projectStore";
import { TextField, SelectField } from "../../components/Field";

export function ConnectionsStep() {
  const connections = useProjectStore(useShallow((s) => s.project.connections ?? []));
  const componentIds = useProjectStore(
    useShallow((s) => s.project.components.map((c) => c.id).filter(Boolean)),
  );
  const addConnection = useProjectStore((s) => s.addConnection);
  const updateConnection = useProjectStore((s) => s.updateConnection);
  const removeConnection = useProjectStore((s) => s.removeConnection);

  const canAdd = componentIds.length >= 2;

  return (
    <div className="step">
      <div className="step__header">
        <h2>Connections</h2>
        <button
          type="button"
          onClick={() =>
            addConnection({
              source: componentIds[0] ?? "",
              target: componentIds[1] ?? "",
              role: "",
            })
          }
          disabled={!canAdd}
        >
          + Add connection
        </button>
      </div>

      <p className="step__help">
        A connection describes how two components relate: which one reads from which,
        writes to which, or orchestrates which. You need at least two components first.
      </p>

      {!canAdd ? (
        <p className="step__empty">
          You need at least two named components before you can connect them.
          Go to the Components step first.
        </p>
      ) : connections.length === 0 ? (
        <p className="step__empty">No connections yet. Click "Add connection" to start.</p>
      ) : (
        connections.map((conn, index) => (
          <fieldset key={index} className="component-card">
            <legend>Connection {index + 1}</legend>

            <SelectField
              label="Source"
              value={conn.source}
              onChange={(v) => updateConnection(index, { source: v })}
              options={componentIds}
              required
            />

            <SelectField
              label="Target"
              value={conn.target}
              onChange={(v) => updateConnection(index, { target: v })}
              options={componentIds}
              required
            />

            <TextField
              label="Role"
              value={conn.role}
              onChange={(v) => updateConnection(index, { role: v })}
              required
              placeholder="e.g. reads-from, writes-to, orchestrates"
            />

            <button
              type="button"
              className="component-card__remove"
              onClick={() => removeConnection(index)}
            >
              Remove
            </button>
          </fieldset>
        ))
      )}
    </div>
  );
}
