// The Add screen asks its kind in a sheet (components/KindSheet): open it from the kind button, then pick.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

export async function pickKind(name: "Expense" | "Income" | "Transfer"): Promise<void> {
  await userEvent.click(screen.getByRole("button", { name: /^Kind: / }));
  await userEvent.click(await screen.findByRole("button", { name }));
}

/** Pick a line of the "…" menu beside Save. */
export async function fromMenu(label: string) {
  await userEvent.click(screen.getByRole("button", { name: "More" }));
  await userEvent.click(screen.getByRole("button", { name: label }));
}
