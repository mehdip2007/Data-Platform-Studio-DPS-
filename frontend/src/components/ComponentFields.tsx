/**
 * The fields of one component: the form the Wizard's Components step shows on
 * each card and the Canvas shows in its side panel (ADR-0020). One form, so the
 * two views cannot drift apart.
 *
 * The Technology field offers what the server has installed (`GET
 * /v1/technologies`), but still accepts free text: a technology nobody has
 * installed is a validation issue the user should see explained, not a value the
 * form should refuse. Choosing an installed one sets its category.
 *
 * Settings are a form rendered from the technology's settings schema (ADR-0017).
 */

import { useEffect, useId } from "react";
import { useProjectStore, stackCategories } from "../state/projectStore";
import { useTechnologyStore, type SchemaEntry } from "../state/technologyStore";
import { TextField, TextAreaField, SelectField } from "./Field";
import { SettingsForm } from "./SettingsForm";
import type { Component, StackCategory } from "../api/model";

function isStackCategory(value: string): value is StackCategory {
  return (stackCategories as readonly string[]).includes(value);
}

export function ComponentFields({ index, component }: { index: number; component: Component }) {
  const updateComponent = useProjectStore((s) => s.updateComponent);
  const installed = useTechnologyStore((s) => s.installed);
  const fetchAll = useTechnologyStore((s) => s.fetchAll);
  const listId = useId();

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  const offered = installed !== null && installed.length > 0;

  const onTechnology = (technology: string) => {
    const known = installed?.find((t) => t.technology === technology);
    if (known && isStackCategory(known.category)) {
      updateComponent(index, { technology, category: known.category });
    } else {
      updateComponent(index, { technology });
    }
  };

  return (
    <>
      <TextField
        label="ID"
        value={component.id}
        onChange={(v) => updateComponent(index, { id: v })}
        required
        placeholder="e.g. warehouse"
      />

      {offered ? (
        <datalist id={listId}>
          {installed.map((t) => (
            <option key={t.technology} value={t.technology}>
              {t.category}
            </option>
          ))}
        </datalist>
      ) : null}

      <TextField
        label="Technology"
        value={component.technology}
        onChange={onTechnology}
        required
        placeholder="e.g. postgres"
        list={offered ? listId : undefined}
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
    </>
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
