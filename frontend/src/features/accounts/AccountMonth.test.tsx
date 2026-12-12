import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import { account, entry, ids } from "./fixtures";
import type { AccountView } from "./queries";

// Today is 13 Nov 2026 (SIGNED_IN).
const PAGE = `/api/views/accounts/${ids.hdfc}`;

type Month = NonNullable<AccountView["month"]>;

const NOV: Month = {
  month: "2026-11",
  current: true,
  opening: "1270.00",
  closing: "920.00",
  money_in: "50.00",
  money_out: "400.00",
  next: null,
};

const OCT: Month = {
  month: "2026-10",
  current: false,
  opening: "1000.00",
  closing: "1270.00",
  money_in: "500.00",
  money_out: "230.00",
  next: "2026-11",
};

const BY_MONTH: Record<string, AccountView> = {
  "": account({ balance: "920.00", month: NOV, entries: [entry("t-nov", { title: "Rent" })] }),
  "2026-10": account({ balance: "920.00", month: OCT, entries: [entry("t-oct", { title: "Groceries" })] }),
};

function open(path = `/accounts/${ids.hdfc}`) {
  return renderApp(path, {
    ...SIGNED_IN,
    [PAGE]: (url: URL) => [200, BY_MONTH[url.searchParams.get("month") ?? ""]],
  });
}

const hero = () => screen.getByRole("region", { name: "Balance" });

describe("a bank account's page, one month at a time", () => {
  it("a month with nothing in reads a plain 0.00, with no + and no green", async () => {
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [200, account({ month: { ...NOV, money_in: "0.00" } })],
    });
    expect(await screen.findByText("Nov 2026")).toBeInTheDocument();
    expect(hero()).toHaveTextContent(/Money in\s*0\.00Money out/);
    expect(hero()).not.toHaveTextContent("+0.00");
  });

  it("opens on this month: the balance today, what it started at, and the money in and out", async () => {
    open();
    expect(await screen.findByText("Nov 2026")).toBeInTheDocument();
    expect(hero()).toHaveTextContent("920.00");
    expect(hero()).toHaveTextContent(/Today · .*1,270\.00 on 1 Nov/);
    expect(hero()).toHaveTextContent(/Money in\s*\+50\.00/);
    expect(hero()).toHaveTextContent(/Money out\s*400\.00/);
    await userEvent.click(within(hero()).getByRole("button", { name: /choose a month/ }));
    expect(screen.getByRole("button", { name: "December 2026" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Rent/ })).toBeInTheDocument();
  });

  it("goes back to a past month: where it ended, its own entries, and back again", async () => {
    const { router } = open();
    await userEvent.click(await screen.findByRole("button", { name: /choose a month/ }));
    await userEvent.click(screen.getByRole("button", { name: "October 2026" }));
    expect(await screen.findByText("Oct 2026")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?month=2026-10");
    expect(hero()).toHaveTextContent("1,270.00");
    expect(hero()).toHaveTextContent(/On 31 Oct · .*1,000\.00 on 1 Oct/);
    expect(hero()).toHaveTextContent(/Money in\s*\+500\.00/);
    expect(screen.getByRole("button", { name: /Groceries/ })).toBeInTheDocument();
    await userEvent.click(within(hero()).getByRole("button", { name: /choose a month/ }));
    await userEvent.click(screen.getByRole("button", { name: "Back to this month" }));
    // This month: the address drops the month.
    expect(await screen.findByText("Nov 2026")).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });
});
