import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../../test/render";
import { row } from "../../test/transactions";
import { TransactionList } from "./TransactionList";

describe("TransactionList", () => {
  it("groups the rows by day, newest first, with the day's spending", async () => {
    renderInApp(
      <TransactionList
        rows={[
          row({ id: "a", title: "Swiggy", amount: "30" }),
          row({ id: "b", title: "Zomato", amount: "20.50" }),
          row({ id: "c", title: "DMart", date: "2026-11-12", amount: "10" }),
        ]}
        days={[{ date: "2026-11-13", spent: "50.50" }]}
        onOpen={vi.fn()}
      />,
    );
    const days = await screen.findAllByRole("heading", { level: 3 });
    expect(days.map((d) => d.textContent)).toEqual(["Today50.50 spent", "Yesterday"]);
  });

  it("shows money in with a plus and spending plain", async () => {
    renderInApp(
      <TransactionList
        rows={[
          row({
            id: "a",
            title: "Salary",
            kind: "income",
            amount: "50000",
            line: [
              { text: "Bank", joint: "", icon: "landmark" },
              { text: "Salary", joint: " · ", icon: null },
            ],
          }),
          row({ id: "b", title: "Rent", amount: "900" }),
        ]}
        onOpen={vi.fn()}
      />,
    );
    expect(await screen.findByText("+50,000")).toBeInTheDocument();
    expect(screen.getByText("900")).toBeInTheDocument();
  });

  it("folds several opening balances of one day into one row", async () => {
    const opening = { is_system: true, is_opening: true, kind: "transfer" as const };
    renderInApp(
      <TransactionList
        rows={[
          row({ id: "a", title: "Opening balance", line: [{ text: "Bank", joint: "", icon: "landmark" }], ...opening }),
          row({
            id: "b",
            title: "Opening balance",
            line: [{ text: "Card", joint: "", icon: "credit-card" }],
            ...opening,
          }),
          row({ id: "c", title: "Swiggy" }),
        ]}
        onOpen={vi.fn()}
      />,
    );
    const fold = await screen.findByText("Opening balances");
    expect(within(fold.closest("details") ?? document.body).getByText("2 accounts")).toBeInTheDocument();
  });

  it("opens a row's sheet, and the pill opens the related entry instead", async () => {
    const onOpen = vi.fn();
    renderInApp(
      <TransactionList
        rows={[row({ id: "refund", title: "Refund", related: { id: "original", date: "2026-11-02", amount: "100" } })]}
        onOpen={onOpen}
      />,
    );
    await userEvent.click(await screen.findByRole("link", { name: /Related to an entry of 2 Nov/ }));
    expect(onOpen).toHaveBeenLastCalledWith("original");
    await userEvent.click(screen.getByRole("button", { name: /Refund/ }));
    expect(onOpen).toHaveBeenLastCalledWith("refund");
    expect(onOpen).toHaveBeenCalledTimes(2);
  });

  it("has two lines: the category, then the account with its type's icon; nothing under them", async () => {
    renderInApp(
      <TransactionList
        rows={[
          row({
            id: "a",
            line: [
              { text: "Groceries", joint: "", icon: null },
              { text: "HDFC Card (+1)", joint: " · ", icon: "credit-card" },
            ],
          }),
        ]}
        onOpen={vi.fn()}
      />,
    );
    const entry = await screen.findByRole("button", { name: /Swiggy/ });
    expect(entry).toHaveTextContent("Groceries · HDFC Card (+1)");
    expect(entry).not.toHaveTextContent("→");
    expect(entry.querySelectorAll("[data-icon]")).toHaveLength(2); // the tile's icon and the card's
    expect(entry.querySelector('[data-icon="credit-card"]')).not.toBeNull();
  });
});

describe("rows that came out of order", () => {
  it("still stand under their days, newest first, and a row with nothing more to say has no second line", async () => {
    renderInApp(
      <TransactionList
        rows={[
          row({ id: "a", title: "Old", date: "2026-11-11" }),
          row({ id: "b", title: "New", date: "2026-11-13", line: [] }),
          row({ id: "c", title: "Mid", date: "2026-11-12" }),
        ]}
        days={[]}
        onOpen={vi.fn()}
      />,
    );
    const days = await screen.findAllByRole("heading", { level: 3 });
    expect(days.map((d) => d.textContent)).toEqual(["Today", "Yesterday", expect.stringContaining("11 Nov")]);
  });
});
