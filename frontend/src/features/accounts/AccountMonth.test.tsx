import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../../test/render";
import { account, entry, ids } from "../../test/accounts";
import type { AccountView } from "./queries";

// Today is 13 Nov 2026 (SIGNED_IN).
const PAGE = `/api/views/accounts/${ids.hdfc}`;

type Month = NonNullable<AccountView["month"]>;

const NOV: Month = {
  month: "2026-11",
  current: true,
  owed: false,
  opening: "1270.00",
  closing: "920.00",
  money_in: "50.00",
  money_out: "400.00",
  next: null,
};

const OCT: Month = {
  month: "2026-10",
  current: false,
  owed: false,
  opening: "1000.00",
  closing: "1270.00",
  money_in: "500.00",
  money_out: "230.00",
  next: "2026-11",
};

const MONTHS = [
  { month: "2026-10", amount: "1270.00" },
  { month: "2026-11", amount: "920.00" },
];

const BY_MONTH: Record<string, AccountView> = {
  "": account({
    balance: "920.00",
    month: NOV,
    months: MONTHS,
    total: 1,
    entries: [entry("t-nov", { title: "Rent" })],
  }),
  "2026-10": account({
    balance: "920.00",
    month: OCT,
    months: MONTHS,
    total: 2,
    entries: [entry("t-oct", { title: "Groceries" })],
  }),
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
      [PAGE]: [200, account({ month: { ...NOV, money_in: "0.00" }, nearest: "2026-10-04" })],
    });
    expect(await screen.findByText("November")).toBeInTheDocument();
    expect(hero()).toHaveTextContent(/0\sin · 400\sout/);
    expect(hero()).not.toHaveTextContent("+0");
  });

  it("opens on this month: the balance today and the money in and out", async () => {
    open();
    expect(await screen.findByText("November")).toBeInTheDocument();
    expect(screen.getByTestId("summary")).toHaveTextContent(/^November · 1 transaction$/);
    expect(hero()).toHaveTextContent("920");
    expect(hero()).toHaveTextContent(/50\sin · 400\sout/);
    expect(hero()).not.toHaveTextContent("On ");
    expect(screen.getByRole("button", { name: /Rent/ })).toBeInTheDocument();
  });

  it("a quiet month keeps the balance and leads to the nearest month with something in it", async () => {
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: (url: URL) => [
        200,
        url.searchParams.get("month") === "2026-10"
          ? BY_MONTH["2026-10"]
          : account({ balance: "920.00", month: NOV, nearest: "2026-10-04" }),
      ],
    });
    expect(await screen.findByRole("heading", { name: "Nothing in November" })).toBeInTheDocument();
    expect(screen.getByText("The last transaction was on 4 October.")).toBeInTheDocument();
    expect(hero()).toHaveTextContent("920");
    await userEvent.click(screen.getByRole("link", { name: "Go to October" }));
    expect(await screen.findByRole("button", { name: /Groceries/ })).toBeInTheDocument();
  });

  it("an account never used shows no balance and no month, only the first step", async () => {
    renderApp(`/accounts/${ids.hdfc}`, { ...SIGNED_IN, [PAGE]: [200, account({ month: NOV, balance: "0.00" })] });
    expect(await screen.findByRole("heading", { name: "No transactions yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Record a transaction" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Balance" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Months" })).not.toBeInTheDocument();
  });

  it("goes back to a past month: where it ended, its own entries, and back again", async () => {
    const { router } = open();
    await userEvent.click(await screen.findByRole("button", { name: /^October 2026, / }));
    expect(await screen.findByText("October")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?month=2026-10");
    expect(screen.getByTestId("summary")).toHaveTextContent("October · 2 transactions");
    expect(hero()).toHaveTextContent("1,270");
    expect(hero()).toHaveTextContent(/On 31 Oct · 500\sin · 230\sout/);
    expect(screen.getByRole("button", { name: /Groceries/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^November 2026, / }));
    // This month: the address drops the month.
    expect(await screen.findByText("November")).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });

  it("what is owed stands as tall as any other balance", async () => {
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [
        200,
        account({
          name: "Car loan",
          sub: "Loan",
          total: 1,
          month: { ...NOV, owed: true },
          months: MONTHS,
          entries: [entry("t-nov")],
        }),
      ],
    });
    const share = (bar: HTMLElement) => bar.querySelector<HTMLElement>("[style]")?.style.getPropertyValue("--share");
    expect(share(await screen.findByRole("button", { name: /^October 2026, / }))).toBe("100%");
    expect(share(screen.getByRole("button", { name: /^November 2026, / }))).toBe("72.44%");
  });

  it("a loan says what was added and repaid, and has no minus", async () => {
    renderApp(`/accounts/${ids.hdfc}`, {
      ...SIGNED_IN,
      [PAGE]: [200, account({ name: "Car loan", sub: "Loan", month: { ...NOV, owed: true }, nearest: "2026-10-04" })],
    });
    expect(await screen.findByRole("region", { name: "Balance" })).toBeInTheDocument();
    expect(hero()).toHaveTextContent("920");
    expect(hero()).not.toHaveTextContent("−");
    expect(hero()).toHaveTextContent(/50\sadded · 400\srepaid/);
    expect(screen.getByTestId("summary")).toHaveTextContent(/^November$/);
  });
});
