/**
 * Step 2: components — add, edit, remove the technologies in the architecture.
 *
 * The Technology field offers what the server has installed (`GET
 * /v1/technologies`), but still accepts free text: a technology nobody has
 * installed is a validation issue the user should see explained, not a value the
 * form should refuse. Choosing an installed one sets its category.
 *
 * Settings are a form rendered from the technology's settings schema (ADR-0017).
 * Volumes, ports and secrets are carried through from a loaded document but have
 * no inputs yet.
 */

import { useEffect, useId } from "react";
import { useProjectStore, stackCategories } from "../../state/projectStore";
import { useTechnologyStore, type SchemaEntry } from "../../state/technologyStore";
import { TextField, TextAreaField, SelectField } from "../../components/Field";
import { SettingsForm } from "../../components/SettingsForm";
import type { Component, StackCategory } from "../../api/model";

function isStackCategory(value: string): value is StackCategory {
  return (stackCategories as readonly string[]).includes(value);
}

export function ComponentsStep() {
  const components = useProjectStore((s) => s.project.components);
  const addComponent = useProjectStore((s) => s.addComponent);
  const updateComponent = useProjectStore((s) => s.updateComponent);
  const removeComponent = useProjectStore((s) => s.removeComponent);

  const installed = useTechnologyStore((s) => s.installed);
  const listError = useTechnologyStore((s) => s.listError);
  const fetchAll = useTechnologyStore((s) => s.fetchAll);
  const listId = useId();

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  const onTechnology = (index: number, technology: string) => {
    const known = installed?.find((t) => t.technology === technology);
    if (known && isStackCategory(known.category)) {
      updateComponent(index, { technology, category: known.category });
    } else {
      updateComponent(index, { technology });
    }
  };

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

      {installed && installed.length > 0 ? (
        <datalist id={listId}>
          {installed.map((t) => (
            <option key={t.technology} value={t.technology}>
              {t.category}
            </option>
          ))}
        </datalist>
      ) : null}

      {listError ? (
        <p className="step__notice" role="status">
          Could not list the installed technologies ({listError.message}). You can still type one.
        </p>
      ) : installed !== null && installed.length === 0 ? (
        <p className="step__notice" role="status">
          No plugins are installed on the server, so there are no technologies to choose from or
          settings forms to show. You can still type a technology name.
        </p>
      ) : null}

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
              onChange={(v) => onTechnology(index, v)}
              required
              placeholder="e.g. postgres"
              list={installed && installed.length > 0 ? listId : undefined}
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
              placeholder="e.g. 16"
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

            <ComponentSettings index={index} component={component} />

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

/** The settings form for one component, once its technology's schema is known. */
function ComponentSettings({ index, component }: { index: number; component: Component }) {
  const technology = component.technology.trim();
  const fetched = useTechnologyStore((s) => s.schemas[technology]);
  const installed = useTechnologyStore((s) => s.installed);
  const fetchSchema = useTechnologyStore((s) => s.fetchSchema);
  const setSetting = useProjectStore((s) => s.setComponentSetting);
  const setSettings = useProjectStore((s) => s.setComponentSettings);

  // With the installed list in hand, a name not on it is known to be unknown -
  // no request per keystroke while "postgres" is being typed. Without the list
  // (still loading, or it failed), ask the server directly.
  const notInstalled =
    installed !== null && !installed.some((t) => t.technology === technology);
  const entry: SchemaEntry | undefined = notInstalled ? { status: "unknown" } : fetched;

  useEffect(() => {
    if (!notInstalled) void fetchSchema(technology);
  }, [technology, notInstalled, fetchSchema]);

  if (technology === "" || entry === undefined || entry.status === "loading") {
    return null;
  }

  if (entry.status === "error") {
    return (
      <p className="settings__help" role="status">
        Could not load the settings for {technology}: {entry.message}
      </p>
    );
  }

  const schema =
    entry.status === "loaded" ? (entry.detail.settings_schema as Record<string, unknown> | null) : null;

  if (entry.status === "unknown" && component.settings === undefined) {
    return (
      <p className="settings__help">
        No installed plugin provides “{technology}”, so there is no settings form for it.
      </p>
    );
  }

  return (
    <SettingsForm
      schema={schema}
      settings={component.settings}
      onChange={(key, value) => setSetting(index, key, value)}
      onReplace={(settings) => setSettings(index, settings)}
    />
  );
}
