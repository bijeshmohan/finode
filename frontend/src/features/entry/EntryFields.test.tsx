import { screen, waitFor } from "@testing-library/react";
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
  await userEvent.click(screen.getByRole("button", { name: /^From/ }));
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
  it("takes no room until it is asked for, and none when left empty", async () => {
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
    // The name stands under the amount, the field and the button are gone; a tap on it opens the field again.
    expect(screen.queryByLabelText("Payee")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a payee" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Payee: Swiggy Instamart" }));
    expect(screen.getByLabelText("Payee")).toHaveValue("Swiggy Instamart");
    await userEvent.type(screen.getByLabelText("Payee"), "{Enter}");
    expect(screen.getByRole("button", { name: /^From/ })).toHaveTextContent("Account");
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
    await fromMenu("Note");
    await userEvent.type(screen.getByLabelText("Note"), "lunch #work{Enter}");
    expect(screen.getByLabelText("Note")).toHaveValue("lunch #work");
    expect(screen.queryByRole("group", { name: "Tags" })).not.toBeInTheDocument();
    await fromMenu("Tags");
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
