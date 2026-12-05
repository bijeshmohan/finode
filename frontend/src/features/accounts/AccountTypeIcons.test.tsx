// Each account type's icon, as the server names it: the Accounts page's rows (in their tiles), an account's own page and
// the new account form's kinds.
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import { account, accountForm, accounts, card, ids } from "./fixtures";

const PAGE = `/api/views/accounts/${ids.hdfc}`;
const drawn = (element: Element | null | undefined) =>
  element?.querySelector("svg[data-icon]")?.getAttribute("data-icon");

describe("account type icons", () => {
  it("lead each account's row in its tile; a type's heading is a quiet label without one (option D)", async () => {
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts()] });
    const heading = await screen.findByRole("heading", { name: "Credit" });
    expect(drawn(heading.parentElement)).toBeUndefined();
    expect(drawn(screen.getByRole("link", { name: /Visa/ }).querySelector("[data-icon-tile]"))).toBe("credit-card");
    expect(drawn(screen.getByRole("link", { name: /HDFC/ }).querySelector("[data-icon-tile]"))).toBe("banknote");
  });

  it("lead each pinned row, where the types are mixed", async () => {
    const pinned = [card({ pinned: true }), card({ id: ids.visa, name: "Visa", icon: "credit-card", pinned: true })];
    renderApp("/accounts", { ...SIGNED_IN, "/api/views/accounts": [200, accounts({ pinned })] });
    const section = (await screen.findByRole("heading", { name: "Pinned" })).closest("section");
    if (!section) throw new Error("no section");
    expect(within(section).getAllByRole("link").map(drawn)).toEqual(["banknote", "credit-card"]);
  });

  it("leads an account's page in the row's tile, beside its name (option A)", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [200, account()] });
    const heading = await screen.findByRole("heading", { level: 1, name: "HDFC" });
    expect(drawn(heading.closest("header")?.querySelector("[data-icon-tile]"))).toBe("banknote");
    expect(drawn(heading.parentElement)).toBeUndefined();
  });

  it("is left out for an account with no type", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [200, account({ icon: null, badge: "system" })] });
    const heading = await screen.findByRole("heading", { level: 1, name: /HDFC/ });
    expect(drawn(heading.closest("header"))).toBeUndefined();
  });

  it("show on each kind of the new account form", async () => {
    renderApp("/accounts/new", { ...SIGNED_IN, "/api/views/account-form": [200, accountForm()] });
    const kinds = await screen.findByRole("radiogroup", { name: "Kind of account" });
    expect(within(kinds).getAllByRole("radio").map(drawn)).toEqual([
      "banknote",
      "credit-card",
      "trending-up",
      "landmark",
    ]);
    expect(within(kinds).getByRole("radio", { name: "Credit" })).toBeInTheDocument();
  });
});
