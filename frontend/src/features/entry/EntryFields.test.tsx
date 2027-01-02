import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fromMenu, pickKind } from "../../test/kinds";
import { type Answers, calledPaths, renderInApp, SIGNED_IN } from "../../test/render";
import { row } from "../../test/transactions";
import { EntryScreen } from "./EntryScreen";
import { ids, view } from "./fixtures";
import { cleanTag } from "../../lib/tags";

const BASE: Answers = {
  ...SIGNED_IN,
  "/api/entries": [201, { transaction_id: "t1", recorded: "transaction" }],
  "/api/transactions/payee-suggestions": (url) =>
    (url.searchParams.get("payee") ?? "").startsWith("@")
      ? [200, { names: [], contacts: [{ id: ids.ada, name: "Ada" }] }]
      : [
          200,
          {
            names: ["Swiggy", "Swiggy Instamart"].filter((n) =>
              n.toLowerCase().startsWith((url.searchParams.get("payee") ?? "").toLowerCase()),
            ),
            contacts: [],
          },
        ],
  "/api/tags/": [200, [{ tag: "goa-trip", uses: 2, last_used: "2026-11-01" }]],
  "/api/tags/suggestions": [200, ["goa-trip", "work"]],
  "/api/views/related-entries": (url) => [
    200,
    [row({ id: "r1", title: "Amazon", amount: "4998.00", date: "2026-11-02" })].filter((r) =>
      r.title.toLowerCase().includes((url.searchParams.get("q") ?? "").toLowerCase()),
    ),
  ],
};

async function open(answers: Answers = {}) {
  const rendered = renderInApp(<EntryScreen form={view()} />, { ...BASE, ...answers });
  await screen.findByLabelText("Amount");
  return rendered;
}

async function saveExpense() {
  await userEvent.type(screen.getByLabelText("Amount"), "30");
  await userEvent.click(screen.getByRole("button", { name: /^Account/ }));
  await userEvent.click(await screen.findByRole("button", { name: /Bank/ }));
  await userEvent.click(screen.getByRole("button", { name: /^Category/ }));
  await userEvent.click(await screen.findByRole("button", { name: /Food/ }));
  await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
}

async function sent(fetch: Awaited<ReturnType<typeof open>>["fetch"]) {
  await waitFor(() => {
    expect(calledPaths(fetch)).toContain("/api/entries");
  });
  const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === "/api/entries");
  if (!call) throw new Error("not sent");
  return (await call[0].clone().json()) as Record<string, unknown>;
}

describe("the payee", () => {
  it("is a row that turns into its field when tapped, and back when left empty", async () => {
    await open();
    expect(screen.queryByLabelText("Payee")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a payee" }));
    expect(screen.getByLabelText("Payee")).toHaveFocus();
    await userEvent.click(screen.getByLabelText("Amount"));
    expect(screen.queryByLabelText("Payee")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add a payee" })).toBeInTheDocument();
  });

  it("a chip fills the payee only, and the chips narrow as you type", async () => {
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Add a payee" }));
    await userEvent.type(screen.getByLabelText("Payee"), "swiggy i");
    const chips = await screen.findByRole("group", { name: "People you pay" });
    expect(chips).toHaveTextContent("Swiggy Instamart");
    expect(chips).not.toHaveTextContent(/^Swiggy$/);
    await userEvent.click(screen.getByRole("button", { name: "Swiggy Instamart" }));
    // The row says the name; a tap on it opens the field again.
    expect(screen.queryByLabelText("Payee")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a payee" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Payee: Swiggy Instamart" }));
    expect(screen.getByLabelText("Payee")).toHaveValue("Swiggy Instamart");
    await userEvent.type(screen.getByLabelText("Payee"), "{Enter}");
    expect(screen.getByRole("button", { name: /^Account/ })).toHaveTextContent("Choose");
  });

  it("after an @, a contact is named on the entry and sent with it", async () => {
    const { fetch } = await open();
    await userEvent.click(screen.getByRole("button", { name: "Add a payee" }));
    await userEvent.type(screen.getByLabelText("Payee"), "@a");
    await userEvent.click(await screen.findByRole("button", { name: "Ada" }));
    expect(screen.getByText("Nothing is owed.", { exact: false })).toBeInTheDocument();
    await saveExpense();
    expect(await sent(fetch)).toMatchObject({ payee: "Ada", payee_contact: ids.ada });
  });

  it("a transfer cannot name a contact: switching to one takes them off", async () => {
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Add a payee" }));
    await userEvent.type(screen.getByLabelText("Payee"), "@a");
    await userEvent.click(await screen.findByRole("button", { name: "Ada" }));
    await pickKind("Transfer");
    expect(screen.queryByText("Nothing is owed.", { exact: false })).not.toBeInTheDocument();
  });
});

describe("the date", () => {
  it("names the day", async () => {
    await open();
    expect(screen.getByLabelText("Date").closest("label")).toHaveTextContent("Today");
  });
});

describe("a related entry", () => {
  it("is found from the menu, sent with the entry, and can be taken off", async () => {
    const { fetch } = await open();
    await fromMenu("Related entry");
    await userEvent.type(await screen.findByLabelText("Search transactions"), "ama");
    await userEvent.click(await screen.findByRole("button", { name: /Amazon/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Related to .*Amazon/ }));
    await userEvent.click(screen.getByRole("button", { name: "Remove the link" }));
    expect(screen.queryByRole("button", { name: /^Related to/ })).not.toBeInTheDocument();
    await fromMenu("Related entry");
    await userEvent.click(await screen.findByRole("button", { name: /Amazon/ }));
    await saveExpense();
    expect(await sent(fetch)).toMatchObject({ related_id: "r1" });
  });
});

describe("the note and its tags", () => {
  it("tags picked in the row and made in its search are sent; a # in the note stays text", async () => {
    const { fetch } = await open();
    await userEvent.type(screen.getByLabelText("Note"), "lunch #work{Enter}");
    expect(screen.getByLabelText("Note")).toHaveValue("lunch #work");
    expect(screen.queryByRole("group", { name: "Tags" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add tags" }));
    await userEvent.click(await screen.findByRole("button", { name: "goa-trip" }));
    expect(screen.getByRole("button", { name: "goa-trip" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Find or add a tag" }));
    await userEvent.type(screen.getByLabelText("Find or create a tag"), "2026 goa");
    expect(screen.getByText("A tag starts with a letter")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create 2026-goa" })).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Find or create a tag"));
    await userEvent.type(screen.getByLabelText("Find or create a tag"), "Team Lunch");
    await userEvent.click(screen.getByRole("button", { name: "Create team-lunch" }));
    await userEvent.click(screen.getByRole("button", { name: "Close the search" }));
    expect(screen.getByRole("button", { name: "team-lunch" })).toHaveAttribute("aria-pressed", "true");
    // Touching anything else ends the choosing, and the row only names them.
    await userEvent.click(screen.getByLabelText("Amount"));
    expect(screen.getByRole("button", { name: "Tags: goa-trip, team-lunch" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Tags" })).not.toBeInTheDocument();
    await saveExpense();
    expect(await sent(fetch)).toMatchObject({ comment: "lunch #work", tags: ["goa-trip", "team-lunch"] });
  });

  it("cleans a typed tag as the server keeps it", () => {
    expect(cleanTag(" #Goa Trip ")).toBe("goa-trip");
  });
});

describe("a contact named as the payee", () => {
  it("is taken off again with its cross", async () => {
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Add a payee" }));
    await userEvent.type(screen.getByLabelText("Payee"), "@a");
    await userEvent.click(await screen.findByRole("button", { name: "Ada" }));
    await userEvent.click(screen.getByRole("button", { name: "Take the contact off" }));
    expect(screen.queryByText("Nothing is owed.", { exact: false })).not.toBeInTheDocument();
  });

  it("an edit is offered the contacts only, since its payee is already said", async () => {
    const { fetch } = renderInApp(
      <EntryScreen form={view({ editing: true, total: "30.00" })} transactionId="t1" />,
      BASE,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Add a payee" }));
    await userEvent.type(screen.getByLabelText("Payee"), "@a");
    await screen.findByRole("button", { name: "Ada" });
    const asked = fetch.mock.calls.map(([r]) => new URL(r.url)).filter((u) => u.pathname.endsWith("payee-suggestions"));
    expect(asked.at(-1)?.searchParams.get("only")).toBe("contacts");
  });
});

describe("changing the day", () => {
  it("takes the lines' own days with it once they are past", async () => {
    await open();
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-11-02" } });
    expect(screen.getByLabelText("Date").closest("label")).toHaveTextContent("2 Nov");
  });

  it("a line posted on another day goes back to the entry's when its day is cleared", async () => {
    const { fetch } = await open();
    await userEvent.click(screen.getByRole("button", { name: /^Account/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Bank/ }));
    await fromMenu("Posting day");
    const day = await screen.findByLabelText(/Bank/, { selector: "input" });
    fireEvent.change(day, { target: { value: "2026-11-20" } });
    expect(day).toHaveValue("2026-11-20");
    fireEvent.change(day, { target: { value: "" } });
    expect(day).toHaveValue("2026-11-13");
    fireEvent.change(day, { target: { value: "2026-11-21" } });
    fireEvent.change(day, { target: { value: "2026-11-13" } });
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect(((await sent(fetch)).rows as { posted_on: string | null }[]).map((r) => r.posted_on)).toEqual([null, null]);
  });
});

describe("finding the related entry", () => {
  it("says when there is nothing, shows money in with its plus, and a change starts the search again", async () => {
    await open({
      "/api/views/related-entries": (url) =>
        (url.searchParams.get("q") ?? "") === "zz"
          ? [200, []]
          : [200, [row({ id: "r2", title: "Salary", kind: "income", amount: "10.00", line: [] })]],
    });
    await fromMenu("Related entry");
    await userEvent.type(await screen.findByLabelText("Search transactions"), "zz");
    expect(await screen.findByText("Nothing matches.")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Search transactions"));
    const salary = await screen.findByRole("button", { name: /Salary/ });
    expect(salary).toHaveTextContent("+10");
    await userEvent.click(salary);
    await fromMenu("Related entry");
    await userEvent.click(await screen.findByRole("button", { name: /Change|Choose another/ }));
    expect(await screen.findByLabelText("Search transactions")).toBeInTheDocument();
  });

  it("says when there is no earlier entry at all, and an edit never offers itself", async () => {
    const { fetch } = renderInApp(<EntryScreen form={view({ editing: true, total: "30.00" })} transactionId="t1" />, {
      ...BASE,
      "/api/views/related-entries": [200, []],
    });
    await screen.findByLabelText("Amount");
    await fromMenu("Related entry");
    expect(await screen.findByText("No earlier transactions.")).toBeInTheDocument();
    const asked = fetch.mock.calls.map(([r]) => new URL(r.url)).find((u) => u.pathname.endsWith("related-entries"));
    expect(asked?.searchParams.get("exclude")).toBe("t1");
  });
});

describe("the tags' keyboard", () => {
  const field = () => screen.getByLabelText("Find or create a tag");
  async function search() {
    await userEvent.click(screen.getByRole("button", { name: "Add tags" }));
    await userEvent.click(await screen.findByRole("button", { name: "Find or add a tag" }));
  }

  it("Enter makes a new tag, puts on one that matches, and ends the search when nothing is typed", async () => {
    await open();
    await search();
    await screen.findByRole("button", { name: "goa-trip" });
    await userEvent.type(field(), "2026{Enter}");
    expect(field()).toHaveValue("2026");
    await userEvent.clear(field());
    await userEvent.type(field(), "lunch{Enter}");
    expect(field()).toHaveValue("");
    await userEvent.type(field(), "goa-trip{Enter}");
    expect(screen.getByRole("button", { name: "goa-trip" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.type(field(), "{Enter}");
    expect(screen.queryByLabelText("Find or create a tag")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Find or add a tag" }));
    await userEvent.type(field(), "x{Escape}");
    expect(screen.queryByLabelText("Find or create a tag")).not.toBeInTheDocument();
    // A tap takes one off again.
    await userEvent.click(screen.getByRole("button", { name: "goa-trip" }));
    expect(screen.getByRole("button", { name: "goa-trip" })).toHaveAttribute("aria-pressed", "false");
  });

  it("a full entry takes no more, and its row opens the choosing again", async () => {
    const tags = Array.from({ length: 10 }, (_, i) => `t${String(i)}`);
    renderInApp(<EntryScreen form={view({ tags })} />, { ...BASE, "/api/tags/suggestions": "never" });
    await userEvent.click(await screen.findByRole("button", { name: /^Tags: t0, / }));
    await userEvent.click(screen.getByRole("button", { name: "Find or add a tag" }));
    expect(screen.getByText("An entry can have at most 10 tags")).toBeInTheDocument();
    await userEvent.type(field(), "lunch{Enter}");
    expect(field()).toHaveValue("lunch");
    expect(screen.queryByRole("button", { name: "lunch" })).not.toBeInTheDocument();
    await userEvent.clear(field());
    expect(screen.getByRole("button", { name: /goa-trip/ })).toBeDisabled();
  });
});
