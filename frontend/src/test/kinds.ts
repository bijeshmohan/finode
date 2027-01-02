// The Add screen's switch, and what else an entry may say.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

export async function pickKind(name: "Expense" | "Income" | "Transfer"): Promise<void> {
  await userEvent.click(screen.getByRole("radio", { name }));
}

/** Open a line of the "…" menu: what few entries need. */
export async function fromMenu(label: string) {
  await userEvent.click(screen.getByRole("button", { name: "More" }));
  await userEvent.click(screen.getByRole("button", { name: label }));
}
