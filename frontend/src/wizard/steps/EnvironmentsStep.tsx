/**
 * Step 4: environments — named deployment targets with variables.
 *
 * Each environment has a name, a kind (local, production), and free-form
 * key-value variables. The variables editor is intentionally simple in
 * increment 1: add/remove key-value pairs.
 */

import { useShallow } from "zustand/react/shallow";
import { useProjectStore } from "../../state/projectStore";
import { TextField, SelectField } from "../../components/Field";

const ENV_KINDS = ["local", "production"] as const;

export function EnvironmentsStep() {
  const environments = useProjectStore(useShallow((s) => s.project.environments ?? []));
  const addEnvironment = useProjectStore((s) => s.addEnvironment);
  const updateEnvironment = useProjectStore((s) => s.updateEnvironment);
  const removeEnvironment = useProjectStore((s) => s.removeEnvironment);

  return (
    <div className="step">
      <div className="step__header">
        <h2>Environments</h2>
        <button
          type="button"
          onClick={() => addEnvironment({ name: "", kind: "local" })}
        >
          + Add environment
        </button>
      </div>

      <p className="step__help">
        Environments describe where the platform runs — a local Docker Compose setup, a
        production Kubernetes namespace. Variables are key-value pairs passed to components.
      </p>

      {environments.length === 0 ? (
        <p className="step__empty">No environments yet. This step is optional.</p>
      ) : (
        environments.map((env, index) => (
          <fieldset key={index} className="component-card">
            <legend>Environment {index + 1}</legend>

            <TextField
              label="Name"
              value={env.name}
              onChange={(v) => updateEnvironment(index, { name: v })}
              required
              placeholder="e.g. local"
            />

            <SelectField
              label="Kind"
              value={env.kind}
              onChange={(v) => updateEnvironment(index, { kind: v })}
              options={ENV_KINDS}
              required
            />

            <TextField
              label="Description"
              value={env.description ?? ""}
              onChange={(v) => updateEnvironment(index, { description: v })}
              placeholder="e.g. Docker Compose on a laptop"
            />

            <div className="field">
              <label htmlFor={`env-vars-${index}`}>Variables</label>
              <p className="step__help">
                Add variables as <code>KEY=value</code>, one per line. (A structured editor
                is coming in increment 2.)
              </p>
              <textarea
                id={`env-vars-${index}`}
                rows={4}
                defaultValue={Object.entries(env.variables ?? {})
                  .map(([k, v]) => `${k}=${v}`)
                  .join("\n")}
                onBlur={(e) => {
                  const variables: Record<string, string> = {};
                  for (const line of e.target.value.split("\n")) {
                    const eq = line.indexOf("=");
                    if (eq > 0) {
                      variables[line.slice(0, eq).trim()] = line.slice(eq + 1);
                    }
                  }
                  updateEnvironment(index, { variables });
                }}
                placeholder={"LOG_LEVEL=debug\nSPARK_EXECUTOR_INSTANCES=1"}
              />
            </div>

            <button
              type="button"
              className="component-card__remove"
              onClick={() => removeEnvironment(index)}
            >
              Remove
            </button>
          </fieldset>
        ))
      )}
    </div>
  );
}
