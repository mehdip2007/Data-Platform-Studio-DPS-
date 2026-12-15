import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SettingsForm } from "../../src/components/SettingsForm";

const SCHEMA = {
  type: "object",
  properties: {
    threads: { type: "integer", default: 4, description: "Models built concurrently." },
    ratio: { type: "number" },
    target: { type: "string", default: "dev" },
    materialization: { type: "string", enum: ["view", "table"], default: "view" },
    full_refresh: { type: "boolean", default: false },
    extensions: { type: "array", items: { type: "string" }, default: [] },
    tuning: { type: "object", properties: { a: { type: "integer" } } },
  },
};

function renderForm(settings?: Record<string, unknown>, schema: Record<string, unknown> | null = SCHEMA) {
  const onChange = vi.fn((_key: string, _value: unknown) => undefined);
  const onReplace = vi.fn((_settings: Record<string, unknown> | undefined) => undefined);
  render(
    <SettingsForm schema={schema} settings={settings} onChange={onChange} onReplace={onReplace} />,
  );
  return { onChange, onReplace };
}

describe("SettingsForm", () => {
  it("renders one labelled input per property, with the description and default as help", () => {
    renderForm();
    for (const name of ["threads", "ratio", "target", "materialization", "full_refresh", "extensions", "tuning"]) {
      expect(screen.getByLabelText(name)).toBeInTheDocument();
    }
    expect(screen.getByText("Models built concurrently. — default: 4")).toBeInTheDocument();
    expect(screen.getByLabelText("threads")).toHaveAccessibleDescription(
      "Models built concurrently. — default: 4",
    );
  });

  it("shows the default as a placeholder and never writes it", async () => {
    const { onChange } = renderForm();
    expect(screen.getByLabelText("target")).toHaveAttribute("placeholder", "dev");
    await userEvent.click(screen.getByLabelText("target"));
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("target", undefined);
  });

  it("commits integers and numbers as numbers", async () => {
    const { onChange } = renderForm();
    await userEvent.type(screen.getByLabelText("threads"), "8");
    await userEvent.type(screen.getByLabelText("ratio"), "0.5");
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("threads", 8);
    expect(onChange).toHaveBeenCalledWith("ratio", 0.5);
  });

  it("commits strings, and removes an emptied one", async () => {
    const { onChange } = renderForm({ target: "prod" });
    const input = screen.getByLabelText("target");
    expect(input).toHaveValue("prod");
    await userEvent.clear(input);
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("target", undefined);
    await userEvent.type(input, "ci");
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("target", "ci");
  });

  it("offers an enum as a choice, with the default as the unset option", async () => {
    const { onChange } = renderForm();
    const select = screen.getByLabelText("materialization");
    expect(screen.getByRole("option", { name: "— default (view) —" })).toBeInTheDocument();
    await userEvent.selectOptions(select, "table");
    expect(onChange).toHaveBeenCalledWith("materialization", "table");
    await userEvent.selectOptions(select, "");
    expect(onChange).toHaveBeenCalledWith("materialization", undefined);
  });

  it("offers a boolean as true / false / default", async () => {
    const { onChange } = renderForm({ full_refresh: true });
    const select = screen.getByLabelText("full_refresh");
    expect(select).toHaveValue("true");
    await userEvent.selectOptions(select, "false");
    expect(onChange).toHaveBeenCalledWith("full_refresh", false);
    await userEvent.selectOptions(select, "");
    expect(onChange).toHaveBeenCalledWith("full_refresh", undefined);
  });

  it("takes an array of strings as a comma-separated list", async () => {
    const { onChange } = renderForm({ extensions: ["pgcrypto"] });
    const input = screen.getByLabelText("extensions");
    expect(input).toHaveValue("pgcrypto");
    await userEvent.type(input, ", postgis, ");
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("extensions", ["pgcrypto", "postgis"]);
    await userEvent.clear(input);
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("extensions", undefined);
  });

  it("falls back to JSON for a property it cannot render, per property", async () => {
    const { onChange } = renderForm({ tuning: { a: 1 } });
    const box = screen.getByLabelText("tuning");
    expect(box.tagName).toBe("TEXTAREA");
    await userEvent.clear(box);
    await userEvent.type(box, '{{"a": 2}');
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("tuning", { a: 2 });
  });

  it("refuses text that is not JSON, and says why", async () => {
    const { onChange } = renderForm();
    await userEvent.type(screen.getByLabelText("tuning"), "not json");
    await userEvent.tab();
    expect(screen.getByRole("alert")).toHaveTextContent(/not valid JSON/);
    expect(onChange).not.toHaveBeenCalledWith("tuning", expect.anything());
  });

  it("an emptied JSON box removes the key", async () => {
    const { onChange } = renderForm({ tuning: { a: 1 } });
    await userEvent.clear(screen.getByLabelText("tuning"));
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("tuning", undefined);
  });

  it("shows settings the schema does not declare, so they can be removed", async () => {
    const { onChange } = renderForm({ legacy: "x" });
    expect(screen.getByLabelText("legacy (not declared by this technology)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove legacy" }));
    expect(onChange).toHaveBeenCalledWith("legacy", undefined);
  });

  it("an undeclared setting can be edited as JSON", async () => {
    const { onChange } = renderForm({ legacy: "x" });
    const box = screen.getByLabelText("legacy (not declared by this technology)");
    await userEvent.clear(box);
    await userEvent.type(box, "3");
    await userEvent.tab();
    expect(onChange).toHaveBeenCalledWith("legacy", 3);
  });

  it("says so when the technology declares no settings", () => {
    renderForm(undefined, { type: "object" });
    expect(screen.getByText("This technology declares no settings.")).toBeInTheDocument();
  });

  it("uses a property's title as its label when it has one", () => {
    renderForm(undefined, { properties: { wal: { type: "string", title: "WAL level" } } });
    expect(screen.getByLabelText("WAL level")).toBeInTheDocument();
  });

  describe("with no schema", () => {
    it("edits the whole settings object as JSON", async () => {
      const { onReplace } = renderForm({ a: 1 }, null);
      const box = screen.getByLabelText("Settings (JSON object)");
      await userEvent.clear(box);
      await userEvent.type(box, '{{"b": 2}');
      await userEvent.tab();
      expect(onReplace).toHaveBeenCalledWith({ b: 2 });
    });

    it("refuses JSON that is not an object", async () => {
      const { onReplace } = renderForm(undefined, null);
      await userEvent.type(screen.getByLabelText("Settings (JSON object)"), "[[1]");
      await userEvent.tab();
      expect(screen.getByRole("alert")).toHaveTextContent(/must be a JSON object/);
      expect(onReplace).not.toHaveBeenCalled();
    });

    it("an emptied box removes the settings", async () => {
      const { onReplace } = renderForm({ a: 1 }, null);
      await userEvent.clear(screen.getByLabelText("Settings (JSON object)"));
      await userEvent.tab();
      expect(onReplace).toHaveBeenCalledWith(undefined);
    });
  });
});
