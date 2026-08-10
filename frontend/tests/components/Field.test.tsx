import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TextField, TextAreaField, SelectField } from "../../src/components/Field";

describe("TextField", () => {
  it("renders a label associated with the input", () => {
    render(<TextField label="Name" value="" onChange={() => {}} />);
    const input = screen.getByLabelText("Name");
    expect(input).toBeInTheDocument();
  });

  it("fires onChange when typed in", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<TextField label="Name" value="" onChange={onChange} />);

    await user.type(screen.getByLabelText("Name"), "x");
    expect(onChange).toHaveBeenCalledWith("x");
  });

  it("renders the error with role=alert", () => {
    render(<TextField label="Name" value="" onChange={() => {}} error="Required" />);
    const error = screen.getByRole("alert");
    expect(error).toHaveTextContent("Required");
    expect(screen.getByLabelText("Name")).toHaveAttribute("aria-invalid", "true");
  });
});

describe("TextAreaField", () => {
  it("renders a textarea with a label", () => {
    render(<TextAreaField label="Desc" value="" onChange={() => {}} rows={5} />);
    const textarea = screen.getByLabelText("Desc");
    expect(textarea.tagName).toBe("TEXTAREA");
    expect(textarea).toHaveAttribute("rows", "5");
  });
});

describe("SelectField", () => {
  it("renders options from the list", () => {
    render(
      <SelectField
        label="Category"
        value=""
        onChange={() => {}}
        options={["storage", "streaming"]}
      />,
    );

    const select = screen.getByLabelText("Category");
    expect(select.tagName).toBe("SELECT");
    expect(screen.getByText("storage")).toBeInTheDocument();
    expect(screen.getByText("streaming")).toBeInTheDocument();
  });

  it("fires onChange with the selected value", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <SelectField
        label="Category"
        value=""
        onChange={onChange}
        options={["storage", "streaming"]}
      />,
    );

    await user.selectOptions(screen.getByLabelText("Category"), "streaming");
    expect(onChange).toHaveBeenCalledWith("streaming");
  });
});
