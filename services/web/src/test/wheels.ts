// Picks a row of a birth date wheel by its visible text, as a user's click would.
import { fireEvent, screen, within } from "@testing-library/react";

export function chooseOnWheel(wheel: string, row: string) {
  const list = screen.getByRole("listbox", { name: wheel });
  fireEvent.click(within(list).getByRole("option", { name: row }));
}
