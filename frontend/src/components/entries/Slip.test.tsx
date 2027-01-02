import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import icons from "@shared/icons/icons.json";

import { type Answers, renderInApp, SIGNED_IN } from "../../test/render";
import { details, line, row } from "../../test/transactions";
import type { Details } from "./queries";
import { Slip } from "./Slip";

const INR: Answers = { ...SIGNED_IN, "/api/profile/": [200, { default_currency: "INR" }] };
const waits = (left: string): Details["categories"] => ({ ...details().categories, parts: [], split: "0.00", left });

function show(over: Partial<Details>) {
  const onSplit = vi.fn();
  const onOpen = vi.fn();
  renderInApp(
    <Slip details={details(over)} onSplit={onSplit} onOpen={onOpen} actions={<button type="button">Edit</button>} />,
    INR,
  );
  return { onSplit, onOpen };
}
const group = (name: string) => screen.findByRole("region", { name });

describe("an entry's slip", () => {
  it("leads to a contact's page, not to an account that is only theirs", async () => {
    show({
      row: row({ kind: "transfer" }),
      from_lines: [line({ name: "Asha", contact_id: "asha", icon: "user" })],
      to_lines: [line({ name: "EPF", account_id: "epf", icon: "banknote", in_budget: false })],
    });
    expect(await screen.findByRole("link", { name: /Asha/ })).toHaveAttribute("href", "/contacts/asha");
    expect(screen.getByRole("link", { name: /EPF/ })).toHaveAttribute("href", "/accounts/epf");
  });

  it("an opening balance leads nowhere, since it has no page", async () => {
    show({
      row: row({ kind: "transfer", is_opening: true }),
      from_lines: [line({ name: "Opening Balances", account_id: "open", icon: "scale" })],
    });
    expect(await screen.findByText("Opening Balances")).toBeInTheDocument();
  });

  it("names people the money went to with the ones the bill was shared with, and says where each stands", async () => {
    const contact = {
      contact_id: "a",
      name: "Asha",
      share: "500.00",
      direction: "payable" as const,
      outstanding: "200.00",
      settled_on: null,
    };
    show({
      to_lines: [line({ name: "Meera", contact_id: "m", icon: null }), line({ name: "Food", account_id: null })],
      shared_with: {
        your_share: "97.00",
        still_owed: "200.00",
        contacts: [
          contact,
          { ...contact, contact_id: "b", name: "Bina", outstanding: "500.00" },
          { ...contact, contact_id: "c", name: "Chitra", outstanding: "0.00" },
          { ...contact, contact_id: "d", name: "Dev", outstanding: "0.00", settled_on: "2026-11-10" },
          { ...contact, contact_id: "e", name: "Esha", direction: "receivable", outstanding: "200.00" },
        ],
      },
    });
    const names = within(await group("Split"));
    expect(await names.findByText(/^you owe them ₹200$/)).toBeInTheDocument();
    expect(names.getByRole("link", { name: /Bina/ })).toHaveTextContent(/you owe them(?! ₹)/);
    expect(names.getByRole("link", { name: /Chitra/ })).toHaveTextContent("nothing owed");
    expect(names.getByRole("link", { name: /Dev/ })).toHaveTextContent("you paid 10 Nov");
    expect(names.getByRole("link", { name: /Esha/ })).toHaveTextContent(/owes you ₹200/);
    expect(names.getByRole("link", { name: /Meera/ })).toHaveAttribute("href", "/contacts/m");
    expect(screen.getByText(/^Your share/)).toHaveTextContent("Your share ₹97");
  });

  it("what has no category yet is chosen from here", async () => {
    const { onSplit } = show({ categories: waits("597.00") });
    const choose = within(await group("Category")).getByRole("button", { name: "Choose a category" });
    // The Categories tab's tag.
    expect(icons.tag).toContain(choose.querySelector("path")?.getAttribute("d"));
    await userEvent.click(choose);
    expect(onSplit).toHaveBeenCalledExactlyOnceWith("categories");
  });

  it("says why the categories cannot be changed here", async () => {
    show({ categories: { ...waits("597.00"), editable: false, reason: "Change it on the bill." } });
    const category = within(await group("Category"));
    expect(category.getByText("Change it on the bill.")).toBeInTheDocument();
    expect(category.getByText("None yet")).toBeInTheDocument();
    expect(category.queryByText(/Choose/)).toBeNull();
    expect(category.queryByRole("button")).toBeNull();
  });

  it("an envelope opens its split, and one short of money says so", async () => {
    const envelope = { envelope_id: "f", name: "Food", amount: "597.00", balance: "-20.00" };
    const { onSplit } = show({
      envelopes: {
        ...details().envelopes,
        parts: [envelope, { ...envelope, envelope_id: "g", name: "Fun", balance: "5" }],
        left: "0.00",
      },
    });
    await userEvent.click(await screen.findByText("₹20 short"));
    expect(onSplit).toHaveBeenCalledExactlyOnceWith("envelopes");
    expect(screen.getByRole("button", { name: /Fun.*₹5 left/ })).toBeInTheDocument();
  });

  it("lists the related entries, money in with its plus, and the tags in the entry's month", async () => {
    const refund = row({ id: "refund", title: "Refund", kind: "income", amount: "100.00", date: "2026-11-20" });
    const { onOpen } = show({
      related: [refund],
      tags: ["goa-trip", "work"],
      from_lines: Array.from({ length: 9 }, (_, i) =>
        line({ name: `Card ${String(i)}`, account_id: `c${String(i)}`, icon: "credit-card", amount: "66.00" }),
      ),
    });
    const related = await screen.findByRole("button", { name: /Refund/ });
    expect(related).toHaveTextContent("+");
    await userEvent.click(related);
    expect(onOpen).toHaveBeenCalledWith("refund");
    expect(screen.getByRole("link", { name: "goa-trip" })).toHaveAttribute(
      "href",
      "/transactions?month=2026-11&tag=goa-trip",
    );
    // A long one is drawn closer, so all of it is seen without scrolling.
    expect(document.querySelector("[data-long]")).not.toBeNull();
  });

  it("an entry related to an earlier one names that one", async () => {
    show({ related_to: row({ id: "first", title: "Bought", kind: "transfer" }) });
    expect(within(await group("Related")).getByRole("button", { name: /Bought/ })).toBeInTheDocument();
  });
});

describe("the cards of an entry (2027-01-02)", () => {
  /** The cards from the top, each by the names of its rows. */
  const cards = () =>
    [...document.querySelectorAll("[data-cards] > [class*=card]")].map((card) =>
      card.matches("section")
        ? [card.getAttribute("aria-label")]
        : [...card.querySelectorAll("section")].map((part) => part.getAttribute("aria-label")),
    );

  it("an expense: who shared it stays with the payee, the note has no label", async () => {
    const part = { category_id: "f", name: "Food", icon: "utensils", tint: null, amount: "597.00" };
    show({
      from_lines: [line({ name: "HDFC", icon: "banknote" })],
      to_lines: [line({ name: "Food", account_id: null })],
      categories: { ...details().categories, parts: [part], left: "0.00" },
      envelopes: { ...details().envelopes, left: "597.00", direction: "out" },
      shared_with: {
        your_share: "300.00",
        still_owed: "297.00",
        contacts: [
          {
            contact_id: "a",
            name: "Asha",
            share: "297.00",
            direction: "receivable",
            outstanding: "297.00",
            settled_on: null,
          },
        ],
      },
      comment: "Dinner after the match",
      tags: ["friends"],
      related: [row({ id: "refund", title: "Refund", kind: "income" })],
    });
    expect(await group("Note")).toHaveTextContent(/^Dinner after the match$/);
    expect(cards()).toEqual([["Split"], ["Account", "Category"], ["Envelope"], ["Note"], ["Tags"], ["Related"]]);
  });

  it("a transfer reads From, then Into; what it has nothing to say about has no card", async () => {
    show({
      row: row({ kind: "transfer" }),
      from_lines: [line({ name: "HDFC", icon: "banknote" })],
      to_lines: [line({ name: "ICICI", account_id: "i", icon: "banknote" })],
      categories: { ...details().categories, parts: [], left: "0.00" },
      envelopes: { ...details().envelopes, parts: [], left: "0.00", dues: "0.00", direction: "none" },
    });
    await group("From");
    expect(cards()).toEqual([[], ["From", "Into"]]);
  });
});

describe("a line finode has no page for", () => {
  it("is only named: the flag of an opening balance", async () => {
    show({
      row: row({ kind: "transfer" }),
      from_lines: [line({ name: "Opening Balances", account_id: "open", icon: "flag" })],
    });
    expect(await screen.findByText("Opening Balances")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Opening Balances/ })).not.toBeInTheDocument();
  });

  it("a category that can't be changed here is no button", async () => {
    const part = { category_id: "f", name: "Food", icon: "utensils", tint: null, amount: "597.00" };
    show({
      categories: { ...details().categories, editable: false, reason: "It is part of a shared bill.", parts: [part] },
    });
    const category = within(await group("Category"));
    expect(category.getByText("Food")).toBeInTheDocument();
    expect(category.queryByRole("button")).not.toBeInTheDocument();
  });
});
