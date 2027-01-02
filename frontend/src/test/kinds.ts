// The Add screen's switch, and what else an entry may say.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

export async function pickKind(name: "Expense" | "Income" | "Transfer"): Promise<void> {
  await userEvent.click(screen.getByRole("radio", { name }));
}

/** Add something else an entry may say: its own button under the cards, else a line of the "…" menu. */
export async function fromMenu(label: string) {
  const own = screen.queryByRole("button", { name: label });
  if (own) {
    await userEvent.click(own);
    return;
  }
  await userEvent.click(screen.getByRole("button", { name: "More" }));
  await userEvent.click(screen.getByRole("button", { name: label }));
}
