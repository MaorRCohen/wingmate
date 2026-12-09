import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { chooseOnWheel } from "@/test/wheels";

import { BirthDateWheels } from "./BirthDateWheels";

/** The wheels with their value kept, as the signup keeps it. */
function Harness({ onChange }: Readonly<{ onChange: (birth: string) => void }>) {
  const [value, setValue] = useState("");
  return (
    <BirthDateWheels
      value={value}
      onChange={(birth) => {
        setValue(birth);
        onChange(birth);
      }}
    />
  );
}

function wheelOf(name: string) {
  return screen.getByRole("listbox", { name });
}

/** The text of the row the wheel has chosen, read as a screen reader would. */
function chosenRow(name: string): string | undefined {
  return within(wheelOf(name)).getByRole("option", { selected: true }).textContent ?? undefined;
}

describe("the birth date wheels", () => {
  it("sends no date until all three parts are chosen", () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    chooseOnWheel("יום", "14");
    chooseOnWheel("חודש", "יוני");
    expect(onChange).toHaveBeenLastCalledWith("");

    chooseOnWheel("שנה", "1995");
    expect(onChange).toHaveBeenLastCalledWith("1995-06-14");
  });

  it("starts with nothing chosen, on the empty row of each wheel", () => {
    render(<Harness onChange={vi.fn()} />);

    expect(chosenRow("יום")).toBe("לא נבחר");
    expect(chosenRow("חודש")).toBe("לא נבחר");
    expect(chosenRow("שנה")).toBe("לא נבחר");
  });

  it("moves with the arrow keys, PageUp and PageDown, Home and End, and reads the value out", () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    const day = wheelOf("יום");

    fireEvent.keyDown(day, { key: "ArrowDown" });
    expect(chosenRow("יום")).toBe("1");

    fireEvent.keyDown(day, { key: "PageDown" });
    expect(chosenRow("יום")).toBe("11");

    fireEvent.keyDown(day, { key: "End" });
    expect(chosenRow("יום")).toBe("31");

    fireEvent.keyDown(day, { key: "ArrowUp" });
    expect(chosenRow("יום")).toBe("30");

    fireEvent.keyDown(day, { key: "PageUp" });
    expect(chosenRow("יום")).toBe("20");

    fireEvent.keyDown(day, { key: "Home" });
    expect(chosenRow("יום")).toBe("לא נבחר");
    expect(day.getAttribute("aria-activedescendant")).toBe(
      within(day).getByRole("option", { selected: true }).id,
    );
  });

  it("moves the focus to the chosen row when the arrow keys move the choice", () => {
    render(<Harness onChange={vi.fn()} />);
    const day = wheelOf("יום");

    day.focus();
    fireEvent.keyDown(day, { key: "ArrowDown" });
    fireEvent.keyDown(day, { key: "ArrowDown" });

    expect(document.activeElement).toBe(within(day).getByRole("option", { selected: true }));
    expect(chosenRow("יום")).toBe("2");
  });

  it("chooses the focused row with Enter and Space, as a click does", () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    const day = wheelOf("יום");
    const row = (text: string) => within(day).getByRole("option", { name: text });

    row("14").focus();
    fireEvent.keyDown(row("14"), { key: "Enter" });
    expect(chosenRow("יום")).toBe("14");

    row("15").focus();
    // Space would scroll the page: the wheel takes it, so the default is prevented (false).
    expect(fireEvent.keyDown(row("15"), { key: " " })).toBe(false);
    expect(chosenRow("יום")).toBe("15");

    chooseOnWheel("חודש", "יוני");
    chooseOnWheel("שנה", "1995");
    expect(onChange).toHaveBeenLastCalledWith("1995-06-15");
  });

  it("does not move past either end of a wheel", () => {
    render(<Harness onChange={vi.fn()} />);
    const year = wheelOf("שנה");

    fireEvent.keyDown(year, { key: "ArrowUp" });
    expect(chosenRow("שנה")).toBe("לא נבחר");

    fireEvent.keyDown(year, { key: "End" });
    fireEvent.keyDown(year, { key: "ArrowDown" });
    expect(chosenRow("שנה")).toBe("1920");
  });

  it("offers the years from the current year minus 18, newest first, down to 1920", () => {
    render(<Harness onChange={vi.fn()} />);

    const years = within(wheelOf("שנה")).getAllByRole("option").map((option) => option.textContent);
    expect(years[1]).toBe(String(new Date().getFullYear() - 18));
    expect(years.at(-1)).toBe("1920");
  });

  it("follows the month and the leap year for the days", () => {
    render(<Harness onChange={vi.fn()} />);
    const days = () => within(wheelOf("יום")).getAllByRole("option").length;

    chooseOnWheel("חודש", "פברואר");
    expect(days()).toBe(1 + 29); // the year is not chosen, so the leap year is not known

    chooseOnWheel("שנה", "1997");
    expect(days()).toBe(1 + 28);

    chooseOnWheel("שנה", "1996");
    expect(days()).toBe(1 + 29);

    chooseOnWheel("חודש", "אפריל");
    expect(days()).toBe(1 + 30);
  });

  it("brings a day past the end of the month back to the last day", () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    chooseOnWheel("יום", "31");
    chooseOnWheel("חודש", "פברואר");
    chooseOnWheel("שנה", "1997");

    expect(chosenRow("יום")).toBe("28");
    expect(onChange).toHaveBeenLastCalledWith("1997-02-28");
  });

  it("is labelled as the birth date, with each wheel named", () => {
    render(<Harness onChange={vi.fn()} />);

    const group = screen.getByRole("group", { name: "תאריך לידה" });
    expect(group.contains(wheelOf("יום"))).toBe(true);
    expect(wheelOf("חודש").getAttribute("tabindex")).toBe("0");
  });
});
