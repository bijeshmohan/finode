import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderInApp, SIGNED_IN } from "../../test/render";
import { EntryScreen } from "./EntryScreen";
import { view } from "./fixtures";
import type { EntryFormView } from "./queries";

const NEW = "00000000-0000-4000-8000-0000000000n1";

const PARENTS: Partial<EntryFormView> = {
  account_types: [
    { key: "assets.cash", name: "Cash", icon: "banknote", root: "Assets" },
    { key: "liabilities.cards", name: "Credit", icon: "credit-card", root: "Liabilities" },
  ],
};

async function screenWith(form: EntryFormView, answers: Answers) {
  const rendered = renderInApp(<EntryScreen form={form} />, {
    ...SIGNED_IN,
    "/api/entries": [201, { transaction_id: "t1", recorded: "transaction" }],
    ...answers,
  });
  await screen.findByLabelText("Amount");
  return rendered;
}

async function sent(fetch: ReturnType<typeof renderInApp>["fetch"], path: string) {
  await waitFor(() => {
    expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === path)).toBe(true);
  });
  const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === path);
  if (!call) throw new Error(`nothing sent to ${path}`);
  return (await call[0].clone().json()) as Record<string, unknown>;
}

async function openNew(side: string, noun: string) {
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${side}`) }));
  await userEvent.click(await screen.findByRole("button", { name: `＋ New ${noun}` }));
  return screen.findByRole("dialog", { name: `New ${noun}` });
}

describe("adding from the picker", () => {
  it("from an expense's To side it makes an expense category and chooses it", async () => {
    const { fetch } = await screenWith(view(PARENTS), { "/api/categories/": [201, { id: NEW, name: "Coffee" }] });
    await userEvent.type(screen.getByLabelText("Amount"), "30");
    const sheet = await openNew("Category", "category");
    expect(within(sheet).getByPlaceholderText("e.g. Pharmacy")).toBeInTheDocument();
    await userEvent.type(within(sheet).getByLabelText("Name"), "Coffee");
    expect(within(sheet).queryByLabelText("Under")).not.toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole("button", { name: "Add category" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("Choose an icon");
    expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === "/api/categories/")).toBe(false);
    await userEvent.click(within(sheet).getByRole("button", { name: /Choose an icon/ }));
    await userEvent.click(
      within(await screen.findByRole("dialog", { name: "Icon" })).getByRole("button", { name: "coffee" }),
    );
    await userEvent.click(within(sheet).getByRole("button", { name: "Add category" }));
    expect(await sent(fetch, "/api/categories/")).toEqual({ name: "Coffee", kind: "expense", icon: "coffee" });
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "New category" })).not.toBeInTheDocument();
    });
    await userEvent.click(screen.getByRole("button", { name: /^Account/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Bank/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Save/ }));
    expect((await sent(fetch, "/api/entries")).rows).toContainEqual(
      expect.objectContaining({ choice: NEW, side: "debit" }),
    );
  });

  it("from an income's From side, an income one", async () => {
    const { fetch } = await screenWith(view({ ...PARENTS, kind: "income" }), {
      "/api/categories/": [201, { id: NEW, name: "Freelance" }],
    });
    const sheet = await openNew("Category", "category");
    expect(within(sheet).getByPlaceholderText("e.g. Freelance")).toBeInTheDocument();
    await userEvent.type(within(sheet).getByLabelText("Name"), "Freelance");
    await userEvent.click(within(sheet).getByRole("button", { name: /Choose an icon/ }));
    await userEvent.click(
      within(await screen.findByRole("dialog", { name: "Icon" })).getByRole("button", { name: "laptop" }),
    );
    await userEvent.click(within(sheet).getByRole("button", { name: "Add category" }));
    expect(await sent(fetch, "/api/categories/")).toEqual({ name: "Freelance", kind: "income", icon: "laptop" });
  });

  it("an account of the type chosen, with a balance", async () => {
    const { fetch } = await screenWith(view(PARENTS), { "/api/accounts/": [201, { id: NEW, name: "Pluxee" }] });
    const sheet = await openNew("Account", "account");
    const kind = within(sheet).getByRole("radiogroup", { name: "Kind of account" });
    expect(
      within(kind)
        .getAllByRole("radio")
        .map((o) => [o.textContent, o.querySelector("svg")?.getAttribute("data-icon")]),
    ).toEqual([
      ["Cash", "banknote"],
      ["Credit", "credit-card"],
    ]);
    await userEvent.click(within(kind).getByRole("radio", { name: "Cash" }));
    await userEvent.type(within(sheet).getByLabelText("Name"), "Pluxee");
    await userEvent.type(within(sheet).getByLabelText(/Current balance/), "500");
    await userEvent.click(within(sheet).getByRole("button", { name: "Add account" }));
    expect(await sent(fetch, "/api/accounts/")).toMatchObject({
      name: "Pluxee",
      type: "assets.cash",
      balance: "500.00",
    });
  });

  it("a name already taken keeps the sheet open with the server's words", async () => {
    await screenWith(view(PARENTS), {
      "/api/accounts/": [400, { detail: "'Assets' already has an account called 'Bank'!" }],
    });
    const sheet = await openNew("Account", "account");
    await userEvent.type(within(sheet).getByLabelText("Name"), "Bank");
    await userEvent.click(within(sheet).getByRole("button", { name: "Add account" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("already has an account called 'Bank'!");
    expect(screen.getByRole("dialog", { name: "New account" })).toBeInTheDocument();
  });

  it("Cancel keeps the row as it was", async () => {
    await screenWith(view(PARENTS), {});
    const sheet = await openNew("Account", "account");
    await userEvent.click(within(sheet).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog", { name: "New account" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Account/ })).toHaveTextContent("Choose");
  });
});

describe("the kind a new account starts with", () => {
  it("is the first there is when the side's own is not offered", async () => {
    await screenWith(
      view({ account_types: [{ key: "liabilities.cards", name: "Credit", icon: "credit-card", root: "Liabilities" }] }),
      {},
    );
    const sheet = await openNew("Account", "account");
    expect(within(sheet).getByRole("radio", { name: "Credit" })).toBeInTheDocument();
  });

  it("with no kinds to give, nothing is sent", async () => {
    const { fetch } = await screenWith(view({ account_types: [] }), {});
    const sheet = await openNew("Account", "account");
    await userEvent.type(within(sheet).getByLabelText("Name"), "Pluxee");
    await userEvent.click(within(sheet).getByRole("button", { name: "Add account" }));
    expect(fetch.mock.calls.some(([r]) => new URL(r.url).pathname === "/api/accounts/")).toBe(false);
  });
});
