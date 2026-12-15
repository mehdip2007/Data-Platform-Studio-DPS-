/**
 * A component's settings, rendered from its plugin's JSON Schema (ADR-0017).
 *
 * The schema decides which input each property gets; it does not decide whether
 * a value is acceptable. Nothing here checks `minimum`, `pattern` or `if`/`then`
 * — the server's `settings.schema` rule does, and its issues reach the user
 * through validate-on-edit like every other issue. A second validator here
 * would disagree with that one sooner or later, and users would see the wrong one.
 *
 * - An empty input removes the key, so the plugin's default applies. The default
 *   is shown as the placeholder, never written into the document.
 * - Free-text inputs commit on blur, not per keystroke: parsing "1." or "a, " as
 *   the user types would rewrite what they are typing.
 * - A property the form cannot render (nested object, `oneOf`, `$ref`, an array
 *   of non-strings) is a JSON box for that one property; the rest of the form is
 *   unaffected.
 * - A setting in the draft that the schema does not declare is shown, with its
 *   own JSON box, so it can be seen and removed rather than silently kept.
 */

import { useId, useState } from "react";

type Json = unknown;

interface PropertySchema {
  type?: string | string[];
  enum?: Json[];
  items?: { type?: string };
  description?: string;
  default?: Json;
  title?: string;
}

interface SettingsFormProps {
  /** The technology's settings schema, or null when there is none to render from. */
  schema: Record<string, unknown> | null;
  settings: Record<string, unknown> | undefined;
  /** Set one key; `undefined` removes it. */
  onChange: (key: string, value: unknown) => void;
  /** Replace every setting; used when there is no schema to render from. */
  onReplace: (settings: Record<string, unknown> | undefined) => void;
}

type Kind = "enum" | "string" | "number" | "integer" | "boolean" | "string-list" | "json";

function kindOf(property: PropertySchema): Kind {
  if (Array.isArray(property.enum) && property.enum.every((v) => typeof v === "string")) {
    return "enum";
  }
  switch (property.type) {
    case "string":
      return "string";
    case "number":
      return "number";
    case "integer":
      return "integer";
    case "boolean":
      return "boolean";
    case "array":
      return property.items?.type === "string" ? "string-list" : "json";
    default:
      return "json";
  }
}

function propertiesOf(schema: Record<string, unknown> | null): Record<string, PropertySchema> {
  const properties = schema?.properties;
  if (properties === null || typeof properties !== "object") return {};
  return properties as Record<string, PropertySchema>;
}

function describeDefault(value: Json): string | undefined {
  if (value === undefined) return undefined;
  if (Array.isArray(value)) return value.length === 0 ? "default: none" : `default: ${value.join(", ")}`;
  if (typeof value === "object") return `default: ${JSON.stringify(value)}`;
  return `default: ${String(value)}`;
}

export function SettingsForm({ schema, settings, onChange, onReplace }: SettingsFormProps) {
  const properties = propertiesOf(schema);
  const declared = Object.keys(properties);
  const current = settings ?? {};

  if (schema === null) {
    return (
      <fieldset className="settings">
        <legend>Settings</legend>
        <p className="settings__help">
          There is no settings schema to build a form from, so settings are edited as JSON. The
          server still checks them when it validates.
        </p>
        <JsonField
          label="Settings (JSON object)"
          value={settings}
          onCommit={(value) => {
            if (value === undefined) onReplace(undefined);
            else if (value !== null && typeof value === "object" && !Array.isArray(value)) {
              onReplace(value as Record<string, unknown>);
            } else return "Settings must be a JSON object, e.g. {\"key\": \"value\"}.";
            return null;
          }}
        />
      </fieldset>
    );
  }

  const undeclared = Object.keys(current).filter((key) => !declared.includes(key));

  return (
    <fieldset className="settings">
      <legend>Settings</legend>
      {declared.length === 0 ? (
        <p className="settings__help">This technology declares no settings.</p>
      ) : (
        <p className="settings__help">
          Leave a field empty to use the plugin's default. Values are checked by the server when it
          validates.
        </p>
      )}
      {declared.map((key) => (
        <SettingField
          key={`${key}:${JSON.stringify(current[key] ?? null)}`}
          name={key}
          property={properties[key] ?? {}}
          value={current[key]}
          onChange={(value) => onChange(key, value)}
        />
      ))}
      {undeclared.map((key) => (
        <div key={`${key}:${JSON.stringify(current[key] ?? null)}`} className="settings__undeclared">
          <JsonField
            label={`${key} (not declared by this technology)`}
            value={current[key]}
            onCommit={(value) => {
              onChange(key, value);
              return null;
            }}
          />
          <button type="button" onClick={() => onChange(key, undefined)}>
            Remove {key}
          </button>
        </div>
      ))}
    </fieldset>
  );
}

interface SettingFieldProps {
  name: string;
  property: PropertySchema;
  value: unknown;
  onChange: (value: unknown) => void;
}

function SettingField({ name, property, value, onChange }: SettingFieldProps) {
  const id = useId();
  const helpId = `${id}-help`;
  const label = property.title ?? name;
  const help = [property.description, describeDefault(property.default)]
    .filter(Boolean)
    .join(" — ");
  const placeholder = property.default === undefined ? undefined : String(property.default);
  const kind = kindOf(property);

  if (kind === "json") {
    return (
      <JsonField
        label={label}
        help={help}
        value={value}
        onCommit={(parsed) => {
          onChange(parsed);
          return null;
        }}
      />
    );
  }

  let input;
  switch (kind) {
    case "enum":
      input = (
        <select
          id={id}
          value={typeof value === "string" ? value : ""}
          onChange={(e) => onChange(e.target.value === "" ? undefined : e.target.value)}
          aria-describedby={help ? helpId : undefined}
        >
          <option value="">{placeholder ? `— default (${placeholder}) —` : "— not set —"}</option>
          {(property.enum as string[]).map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
      );
      break;
    case "boolean":
      input = (
        <select
          id={id}
          value={typeof value === "boolean" ? String(value) : ""}
          onChange={(e) =>
            onChange(e.target.value === "" ? undefined : e.target.value === "true")
          }
          aria-describedby={help ? helpId : undefined}
        >
          <option value="">{placeholder ? `— default (${placeholder}) —` : "— not set —"}</option>
          <option value="true">true</option>
          <option value="false">false</option>
        </select>
      );
      break;
    case "number":
    case "integer":
      input = (
        <input
          id={id}
          type="number"
          step={kind === "integer" ? 1 : "any"}
          defaultValue={typeof value === "number" ? String(value) : ""}
          placeholder={placeholder}
          onBlur={(e) => {
            const raw = e.target.value.trim();
            onChange(raw === "" ? undefined : Number(raw));
          }}
          aria-describedby={help ? helpId : undefined}
        />
      );
      break;
    case "string-list":
      input = (
        <input
          id={id}
          type="text"
          defaultValue={Array.isArray(value) ? value.join(", ") : ""}
          placeholder="comma-separated"
          onBlur={(e) => {
            const items = e.target.value
              .split(",")
              .map((item) => item.trim())
              .filter((item) => item !== "");
            onChange(items.length === 0 ? undefined : items);
          }}
          aria-describedby={help ? helpId : undefined}
        />
      );
      break;
    default:
      input = (
        <input
          id={id}
          type="text"
          defaultValue={typeof value === "string" ? value : ""}
          placeholder={placeholder}
          onBlur={(e) => onChange(e.target.value === "" ? undefined : e.target.value)}
          aria-describedby={help ? helpId : undefined}
        />
      );
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {input}
      {help ? (
        <p id={helpId} className="field__help">
          {help}
        </p>
      ) : null}
    </div>
  );
}

interface JsonFieldProps {
  label: string;
  help?: string;
  value: unknown;
  /** Receives the parsed value (`undefined` when emptied); returns an error message or null. */
  onCommit: (value: unknown) => string | null;
}

/**
 * A JSON text box. Parsing is not validating: text that is not JSON cannot be put
 * in the document at all, so it is reported here and left uncommitted. Whether
 * the JSON is an acceptable *setting* is still the server's call.
 */
function JsonField({ label, help, value, onCommit }: JsonFieldProps) {
  const id = useId();
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const [error, setError] = useState<string | null>(null);
  const describedBy = [help ? helpId : null, error ? errorId : null].filter(Boolean).join(" ");

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <textarea
        id={id}
        rows={3}
        className="field__json"
        defaultValue={value === undefined ? "" : JSON.stringify(value, null, 2)}
        onBlur={(e) => {
          const raw = e.target.value.trim();
          if (raw === "") {
            setError(onCommit(undefined));
            return;
          }
          let parsed: unknown;
          try {
            parsed = JSON.parse(raw);
          } catch {
            setError("This is not valid JSON, so it has not been saved into the draft.");
            return;
          }
          setError(onCommit(parsed));
        }}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
      />
      {help ? (
        <p id={helpId} className="field__help">
          {help}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="field__error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
