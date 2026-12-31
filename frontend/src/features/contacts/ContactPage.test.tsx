import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { pressEscape } from "../../test/escape";
import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { entry, ids, contact } from "./fixtures";
import type { ContactEntryView, ContactView } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const PATH = `/api/views/contacts/${ids.alice}`;

function open(view: ContactView = contact(), more: Answers = {}) {
  return renderApp(`/contacts/${ids.alice}`, { ...SIGNED_IN, ...INR, [PATH]: [200, view], ...more });
}

async function menu() {
  await userEvent.click(await screen.findByLabelText("More actions"));
}

async function sheetOf(name: RegExp, sheet: ContactEntryView, more: Answers = {}) {
  const result = open(contact(), { [`${PATH}/entries/${sheet.transaction_id}`]: [200, sheet], ...more });
  await userEvent.click(await screen.findByRole("button", { name }));
  return { ...result, dialog: await screen.findByRole("dialog", { name: sheet.title }) };
}

/** The tile under a section's head. */
async function tileAfter(heading: string): Promise<HTMLElement> {
  const tile = (await screen.findByRole("heading", { name: heading })).parentElement?.nextElementSibling;
  if (!(tile instanceof HTMLElement)) throw new Error(`no tile under ${heading}`);
  return tile;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("a contact's page", () => {
  it("says who owes whom, with their details and the way back", async () => {
    open();
    expect(await screen.findByRole("heading", { level: 1, name: "Alice" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Contacts" }).map((l) => l.getAttribute("href"))).toContain("/contacts");
    expect(screen.getByText("99 · alice@example.com")).toBeInTheDocument();
    expect(screen.getByText("Alice owes you")).toBeInTheDocument();
    expect(screen.getByTestId("contact-figure")).toHaveTextContent("₹400");
  });

  it("reads you owe them, and all settled up", async () => {
    open(contact({ net: "-150", receivable: "0", payable: "150" }));
    expect(await screen.findByText("You owe Alice")).toBeInTheDocument();
    expect(screen.getByTestId("contact-figure")).toHaveTextContent("₹150");
  });

  it("says what is owed on each side when part of it is outside the budget, and settles each apart", async () => {
    open(
      contact({
        net: "50400",
        receivable_outside: "50000",
        inside_net: "400",
        outside_net: "50000",
        open: [
          {
            transaction_id: ids.loan,
            name: "Loan",
            date: "2026-11-02",
            who: null,
            settled: null,
            original: "50000",
            outstanding: "50000",
            receivable: true,
            outside: true,
          },
        ],
      }),
    );
    expect(await screen.findByTestId("contact-sides")).toHaveTextContent(
      "Owes you 400 inside the budget · Owes you 50,000 outside the budget",
    );
    expect(screen.getByRole("button", { name: /Loan.*outside the budget/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settle outside" }).getAttribute("href")).toContain("outside=1");
    await menu();
    expect(screen.getByRole("link", { name: /Forgive Alice \(outside the budget\)/ }).getAttribute("href")).toBe(
      `/contacts/${ids.alice}/forgive?outside=1`,
    );
  });

  it("all settled up", async () => {
    open(contact({ net: "0", receivable: "0", payable: "0", open: [] }));
    expect(await screen.findByText("All settled up")).toBeInTheDocument();
  });

  it("offers the short-hands to the Add screen, Lend and Borrow outside the budget, Settle only while something is owed", async () => {
    open();
    const go = `&back=/contacts/${ids.alice}`;
    expect(await screen.findByRole("link", { name: "Expense" })).toHaveAttribute(
      "href",
      `/transactions/new?mode=split&with=${ids.alice}${go}`,
    );
    expect(screen.getByRole("link", { name: "Lend" })).toHaveAttribute(
      "href",
      `/transactions/new?move=lend&with=${ids.alice}&outside=1${go}`,
    );
    expect(screen.getByRole("link", { name: "Borrow" })).toHaveAttribute(
      "href",
      `/transactions/new?move=borrow&with=${ids.alice}&outside=1${go}`,
    );
    expect(screen.getByRole("link", { name: "Settle" })).toHaveAttribute(
      "href",
      `/transactions/new?move=settle&with=${ids.alice}${go}`,
    );
  });

  it("an archived contact has no short-hands, and is restored from the menu", async () => {
    const { fetch } = open(contact({ archived: true, net: "0", receivable: "0", payable: "0", open: [] }), {
      [`/api/contacts/${ids.alice}/restore`]: [200, {}],
    });
    expect(await screen.findByText("archived")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Lend" })).not.toBeInTheDocument();
    await menu();
    expect(screen.queryByRole("link", { name: "Add an opening balance" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Restore Alice" }));
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === `/api/contacts/${ids.alice}/restore`)).toBe(
        true,
      );
    });
    expect(await screen.findByText("Contact restored")).toBeInTheDocument();
  });

  it("the menu archives only when nothing is owed", async () => {
    open();
    await menu();
    expect(screen.getByRole("link", { name: "Edit" })).toHaveAttribute("href", `/contacts/${ids.alice}/edit`);
    expect(screen.getByRole("link", { name: "Add an opening balance" })).toHaveAttribute(
      "href",
      `/contacts/${ids.alice}/opening`,
    );
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  });

  it("archives someone nothing is owed with", async () => {
    const { fetch } = open(contact({ net: "0", receivable: "0", payable: "0", open: [] }), {
      [`/api/contacts/${ids.alice}/archive`]: [200, {}],
    });
    await menu();
    expect(
      screen.getByText("Archiving hides Alice from new entries. What you did together stays."),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === `/api/contacts/${ids.alice}/archive`)).toBe(
        true,
      );
    });
  });

  it("Remove archives someone with history, and deletes someone never dealt with", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { router } = open(contact(), { [`/api/contacts/${ids.alice}`]: [200, { outcome: "archived" }] });
    await menu();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(ask).toHaveBeenCalledWith(
      "Remove Alice? Someone you never dealt with is deleted; otherwise they are archived.",
    );
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/contacts");
    });
    expect(await screen.findByText("Contact archived. Their history stays.")).toBeInTheDocument();
  });

  it("a contact removed for good is not kept to come back to", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { router, queryClient } = open(contact(), { [`/api/contacts/${ids.alice}`]: [200, { outcome: "deleted" }] });
    await menu();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/contacts");
    });
    expect(await screen.findByText("Contact removed")).toBeInTheDocument();
    await waitFor(() => {
      expect(queryClient.getQueryData(["views", "contact", ids.alice])).toBeUndefined();
    });
    expect(router.state.historyAction).toBe("REPLACE");
  });

  it("a removal refused shows the server's words", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    open(contact(), { [`/api/contacts/${ids.alice}`]: [400, { detail: "Alice still owes you 400!" }] });
    await menu();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Alice still owes you 400!");
  });

  it("lists what is open and what was done, each with its line", async () => {
    open();
    const open_ = await tileAfter("Open");
    expect(within(open_).getByRole("button", { name: /Loan/ })).toHaveTextContent("Mon, 2 Nov · 100 of 500 paid");
    expect(within(open_).getByText("400")).toHaveClass(/income/);
    const activity = await tileAfter("Activity");
    expect(within(activity).getByRole("button", { name: /Paid back/ })).toHaveTextContent("Thu, 5 Nov");
    expect(within(activity).getByText("100")).toHaveClass(/income/);
    expect(within(activity).getByRole("button", { name: /Loan/ })).toHaveTextContent("Mon, 2 Nov · Rent help");
  });

  it("an open row says which way when the contact is owed both ways", async () => {
    open(
      contact({
        open: [
          {
            transaction_id: ids.loan,
            name: "Loan",
            date: "2026-11-02",
            who: "they owe you",
            settled: null,
            original: "500",
            outstanding: "500",
            receivable: true,
            outside: false,
          },
        ],
      }),
    );
    expect(await screen.findByRole("button", { name: /Loan.*they owe you/ })).toBeInTheDocument();
  });

  it("says when older entries are not shown, and when there is nothing yet", async () => {
    open(contact({ more_activity: 1 }));
    expect(await screen.findByText("1 older entry not shown.")).toBeInTheDocument();
  });

  it("nothing yet", async () => {
    open(contact({ activity: [], open: [] }));
    expect(await screen.findByText("Nothing yet with Alice.")).toBeInTheDocument();
  });

  it("someone nothing was recorded with: the three ways to begin, once, and no empty card", async () => {
    open(contact({ activity: [], open: [], receivable: "0", payable: "0", net: "0" }));
    expect(await screen.findByRole("heading", { name: "Nothing with Alice yet" })).toBeInTheDocument();
    for (const name of ["Expense", "Lend", "Borrow"])
      expect(within(screen.getByRole("main")).getAllByRole("link", { name })).toHaveLength(1);
    expect(screen.queryByRole("heading", { name: "Activity" })).not.toBeInTheDocument();
  });
});

describe("an entry's sheet", () => {
  it("says what it was and reverses it after asking", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { dialog, fetch } = await sheetOf(/^Loan.*Rent help/, entry(), {
      [`/api/contacts/${ids.alice}/entries/${ids.loan}/reverse`]: [204, null],
    });
    expect(within(dialog).getByText("Mon, 2 Nov · Alice")).toBeInTheDocument();
    expect(within(dialog).getByText("500")).toBeInTheDocument();
    expect(within(dialog).getByText("Rent help")).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "Reversing removes it for good, as if it had never happened. It can't be reversed while something has been paid back against it.",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Reverse" }));
    expect(ask).toHaveBeenCalledWith("Reverse this? It is removed for good.");
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(true);
    });
    expect(await screen.findByText("Reversed. It is as if it never happened.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Loan" })).not.toBeInTheDocument();
    });
  });

  it("a refusal stays in the sheet", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { dialog } = await sheetOf(/^Loan.*Rent help/, entry(), {
      [`/api/contacts/${ids.alice}/entries/${ids.loan}/reverse`]: [
        400,
        { detail: "something was settled against it: reverse the settlement first!" },
      ],
    });
    await userEvent.click(within(dialog).getByRole("button", { name: "Reverse" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("settled against it");
    expect(screen.getByRole("dialog", { name: "Loan" })).toBeInTheDocument();
  });

  it("an opening balance can be edited, an evened-out entry cannot be reversed", async () => {
    const { dialog } = await sheetOf(
      /^Loan.*Rent help/,
      entry({ title: "Opening balance", can_edit: true, notes: [] }),
    );
    expect(within(dialog).getByRole("link", { name: "Edit" })).toHaveAttribute(
      "href",
      `/contacts/${ids.alice}/opening/${ids.loan}/edit`,
    );
  });

  it("an evened-out entry has no Reverse", async () => {
    const { dialog } = await sheetOf(
      /^Loan.*Rent help/,
      entry({ title: "Evened out", can_reverse: false, notes: ["What each owed the other was cleared."] }),
    );
    expect(within(dialog).getByText("What each owed the other was cleared.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Reverse" })).not.toBeInTheDocument();
  });
});

describe("what else a contact's page says", () => {
  const LOAN = contact().open[0];
  if (!LOAN) throw new Error("no loan");

  it("an open entry opens in its sheet, which closes again", async () => {
    open(contact(), { [`${PATH}/entries/${ids.loan}`]: [200, entry()] });
    await userEvent.click(within(await tileAfter("Open")).getByRole("button", { name: /Loan/ }));
    expect(await screen.findByRole("dialog", { name: "Loan" })).toBeInTheDocument();
    await pressEscape();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("an entry that cannot be read says so in its sheet, under the name it had", async () => {
    open(contact(), { [`${PATH}/entries/${ids.loan}`]: [500, { detail: "The books are being mended." }] });
    await userEvent.click(within(await tileAfter("Open")).getByRole("button", { name: /Loan/ }));
    const sheet = within(await screen.findByRole("dialog", { name: "Loan" }));
    expect(await sheet.findByRole("alert")).toHaveTextContent("The books are being mended.");
  });

  it("reversing that is not confirmed reverses nothing", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const { fetch, dialog } = await sheetOf(/^Paid back/, entry({ transaction_id: ids.paid, title: "Paid back" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Reverse" }));
    expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(false);
  });

  it("removing that is not confirmed removes nothing, and the menu closes when told to", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const { fetch } = open();
    await menu();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(fetch.mock.calls.some(([r]) => r.method === "DELETE")).toBe(false);
    await menu();
    await waitFor(() => {
      expect(screen.getByLabelText("More actions").closest("details")?.open).toBe(false);
    });
  });

  it("what you owe outside is told apart from what they owe inside", async () => {
    open(
      contact({
        inside_net: "0",
        receivable: "0",
        payable_outside: "900",
        outside_net: "-900",
        net: "-900",
        open: [{ ...LOAN, receivable: false, outside: true }],
        activity: [
          {
            transaction_id: ids.loan,
            title: "Loan",
            date: "2026-11-02",
            sub: null,
            amount: "900.00",
            income: true,
            outside: true,
          },
        ],
        more_activity: 1,
      }),
    );
    expect(await screen.findByRole("link", { name: "Settle" })).toHaveAttribute(
      "href",
      `/transactions/new?move=settle&with=${ids.alice}&outside=1&back=/contacts/${ids.alice}`,
    );
    expect(screen.getByText("1 older entry not shown.")).toBeInTheDocument();
    expect(screen.getAllByText(/· outside the budget/).length).toBeGreaterThan(0);
    await menu();
    expect(screen.getByRole("link", { name: /^Alice let you off \(outside the budget\)/ })).toBeInTheDocument();
  });

  it("settled inside while something is owed outside, each side says so", async () => {
    open(contact({ inside_net: "-20", payable: "20", receivable: "0", outside_net: "-900", payable_outside: "900" }));
    expect(await screen.findByTestId("contact-sides")).toHaveTextContent(
      "You owe 20 inside the budget · You owe 900 outside the budget",
    );
    expect(screen.getByRole("link", { name: "Settle outside" })).toBeInTheDocument();
  });

  it("someone archived before anything was recorded says so", async () => {
    open(contact({ archived: true, net: "0", receivable: "0", inside_net: "0", open: [], activity: [] }));
    expect(await screen.findByText("They were archived before anything was recorded.")).toBeInTheDocument();
  });
});

describe("several older entries", () => {
  it("are counted in the plural", async () => {
    open(contact({ more_activity: 3 }));
    expect(await screen.findByText("3 older entries not shown.")).toBeInTheDocument();
  });
});
