/**
 * Step 2: components — add, edit, remove the technologies in the architecture.
 *
 * Each card is `ComponentFields`, the same form the Canvas side panel shows.
 * Volumes, ports and secrets are carried through from a loaded document but have
 * no inputs yet.
 */

import { useEffect } from "react";
import { useProjectStore } from "../../state/projectStore";
import { useTechnologyStore } from "../../state/technologyStore";
import { ComponentFields } from "../../components/ComponentFields";
import { TechnologyNotice } from "../../components/TechnologyNotice";

export function ComponentsStep() {
  const components = useProjectStore((s) => s.project.components);
  const addComponent = useProjectStore((s) => s.addComponent);
  const removeComponent = useProjectStore((s) => s.removeComponent);

  const installed = useTechnologyStore((s) => s.installed);
  const listError = useTechnologyStore((s) => s.listError);
  const fetchAll = useTechnologyStore((s) => s.fetchAll);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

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

      <TechnologyNotice installed={installed} listError={listError} />

      {components.length === 0 ? (
        <p className="step__empty">No components yet. Click "Add component" to start.</p>
      ) : (
        components.map((component, index) => (
          <fieldset key={index} className="component-card">
            <legend>Component {index + 1}</legend>

            <ComponentFields index={index} component={component} />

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
