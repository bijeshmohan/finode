import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { components } from "../../api/schema";
import { renderApp, SIGNED_IN } from "../../test/render";
import { row } from "../transactions/fixtures";

type HomeView = components["schemas"]["HomeView"];

function home(overrides: Partial<HomeView> = {}): HomeView {
  return {
    greeting: "Good morning, Bijesh",
    month: "2026-11",
    is_current: true,
    has_recorded: true,
    glance: {
      has_budget: true,
      left: "400",
      spent: "600",
      assigned: "1000",
      carried: "0",
      of: "1000",
      percent: 60,
      pace: 43,
    },
    spent: "600",
    steps: null,
    steps_done: 3,
    steps_total: 3,
    days_left: 18,
    per_day: "22",
    pace: {
      this_month: [0, 100, 300, 400],
      last_month: [0, 200, 300, 500, 600],
      budget: 900,
      last_month_name: "October",
      last_by_now: "800",
      versus_last: "-200",
    },
    soon: null,
    where: [],
    watch: [],
    insight: null,
    worth: null,
    ...overrides,
  };
}

function list(rows = [row()]) {
  return {
    month: "2026-11",
    is_current: true,
    rows,
    days: [],
    total: rows.length,
    summary: null,
    upcoming: [],
    upcoming_total: null,
    error: null,
    applied: [],
  };
}

const INR = { "/api/profile/": [200, { default_currency: "INR" }] as [number, unknown] };

describe("Home", () => {
  it("a new person sees what to do first", async () => {
    renderApp("/", {
      ...SIGNED_IN,
      "/api/views/home": [
        200,
        home({
          has_recorded: false,
          steps: [
            { key: "account", title: "Add a bank account, cash or card", done: false, hint: null },
            { key: "spend", title: "Record your first spend", done: false, hint: "Takes about ten seconds" },
            { key: "budget", title: "Give your money a job", done: false, hint: "Set aside rent and food" },
          ],
          steps_done: 0,
        }),
      ],
    });
    expect(await screen.findByText("Nothing recorded yet.")).toBeInTheDocument();
    expect(screen.getByText("Get started · 0 of 3")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Add a bank account/ })).toHaveAttribute("href", "/accounts/new");
    expect(screen.getByRole("link", { name: /Record your first spend/ })).toHaveAttribute("href", "/transactions/new");
    expect(screen.getByRole("link", { name: /Give your money a job/ })).toHaveAttribute("href", "/budget");
    expect(screen.getByRole("link", { name: "Import it" })).toHaveAttribute("href", "/settings/data#import");
  });

  it("overspent: the figure is the real negative, in red", async () => {
    renderApp("/", {
      ...SIGNED_IN,
      ...INR,
      "/api/views/home": [
        200,
        home({
          glance: {
            has_budget: true,
            left: "-50.50",
            spent: "150.50",
            assigned: "100",
            carried: "0",
            of: "150.50",
            percent: 100,
            pace: 43,
          },
        }),
      ],
    });
    expect(await screen.findByText("Over budget")).toBeInTheDocument();
    const figure = screen.getByTestId("glance-figure");
    await waitFor(() => {
      expect(figure).toHaveTextContent("₹−50.50");
    });
    expect(figure.className).toMatch(/over/);
    expect(
      screen.getByRole("img", { name: "What November spent day by day, against October and the budget" }),
    ).toBeInTheDocument();
  });

  it("greets in the top bar instead of saying Home (the owner's choice, 2026-12-01)", async () => {
    renderApp("/", { ...SIGNED_IN, ...INR, "/api/views/home": [200, home()] });
    await screen.findByText("Left to spend");
    const bar = screen.getByRole("banner", { name: "Top bar" });
    expect(within(bar).getByRole("heading", { level: 1 })).toHaveTextContent("Good morning, Bijesh");
  });

  it("with money left, the figure is plain", async () => {
    renderApp("/", { ...SIGNED_IN, ...INR, "/api/views/home": [200, home()] });
    expect(await screen.findByText("Left to spend")).toBeInTheDocument();
    expect(screen.getByTestId("glance-figure").className).not.toMatch(/over/);
    expect(screen.getByText(/Spent so far 600 of 1,000/)).toHaveTextContent(
      "Spent so far 600 of 1,000 · ₹200 less than by 13 Oct",
    );
    expect(screen.getByText(/a day/).closest("p")).toHaveTextContent("About ₹22 a day for 18 days");
  });

  it("shows the next 7 days, where the money went and net worth", async () => {
    const tiles = home({
      soon: {
        rows: [
          {
            date: "2026-11-15",
            title: "HDFC Regalia bill",
            amount: "18420",
            kind: "transfer",
            icon: "credit-card",
            tint: "slate",
            line: [],
            bill: true,
            account_id: "card-1",
          },
          {
            date: "2026-11-18",
            title: "Netflix",
            amount: "649",
            kind: "expense",
            icon: "tv",
            tint: null,
            line: [{ text: "HDFC", joint: "", icon: null }],
            bill: false,
            account_id: null,
          },
        ],
        going_out: "19069",
        cash_after: "55131",
      },
      where: [
        { category_id: "c-food", name: "Food", icon: "utensils", tint: null, amount: "400", part: 667 },
        { category_id: null, name: "Other", icon: "circle-ellipsis", tint: "slate", amount: "200", part: 333 },
      ],
      watch: [
        {
          category_id: "c-shop",
          name: "Shopping",
          icon: "shopping-bag",
          tint: null,
          spent: "620",
          of: "500",
          left: "-120",
        },
      ],
      insight: {
        category_id: "c-fuel",
        name: "Fuel",
        icon: "fuel",
        tint: null,
        difference: "90",
        less: true,
        last_month_name: "October",
      },
      worth: { total: "1236200", change: "38400" },
    });
    renderApp("/", { ...SIGNED_IN, ...INR, "/api/views/home": [200, tiles] });
    const soon = await screen.findByRole("region", { name: "Next 7 days" });
    expect(within(soon).getByRole("link", { name: /HDFC Regalia bill/ })).toHaveAttribute(
      "href",
      "/transactions/new?pay=card-1&amount=18420&back=/",
    );
    expect(within(soon).getByText("Due Sun, 15 Nov")).toBeInTheDocument();
    expect(within(soon).getByText("Wed, 18 Nov · HDFC")).toBeInTheDocument();
    expect(soon).toHaveTextContent("Your bank and cash will still hold ₹55,131");
    const where = screen.getByRole("region", { name: "Where it went" });
    expect(where).toHaveTextContent("Food ₹400");
    expect(within(where).getByRole("link", { name: /Shopping/ })).toHaveTextContent("₹120 over");
    expect(where).toHaveTextContent("Fuel is ₹90 less than by this day in October");
    const worth = screen.getByRole("region", { name: "Net worth" });
    expect(worth).toHaveTextContent("₹12,36,200");
    expect(worth).toHaveTextContent("+₹38,400 this month");
  });

  it("the info button shows how left to spend is worked out", async () => {
    renderApp("/", { ...SIGNED_IN, ...INR, "/api/views/home": [200, home()] });
    await userEvent.click(await screen.findByLabelText("How what is left to spend is worked out"));
    const panel = screen.getByRole("region", { name: "How this is worked out" });
    expect(within(panel).getByText("Assigned in November")).toBeInTheDocument();
    expect(within(panel).getByText("Left to spend")).toBeInTheDocument();
    expect(await within(panel).findByText("₹400")).toBeInTheDocument();
  });

  it("without a budget, it says what was spent and how to plan", async () => {
    renderApp("/", {
      ...SIGNED_IN,
      "/api/views/home": [200, home({ glance: { ...home().glance, has_budget: false } })],
    });
    expect(await screen.findByText("Spent")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Set up your budget" })).toHaveAttribute("href", "/budget?month=2026-11");
  });

  it("lists the month's first entries and links to all of them", async () => {
    renderApp("/", { ...SIGNED_IN, "/api/views/home": [200, home()], "/api/views/transactions": [200, list()] });
    expect(await screen.findByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All transactions ›" })).toHaveAttribute(
      "href",
      "/transactions?month=2026-11",
    );
  });

  it("a month with nothing says so", async () => {
    renderApp("/?month=2026-10", {
      ...SIGNED_IN,
      "/api/views/home": [200, home({ month: "2026-10", is_current: false })],
      "/api/views/transactions": [200, list([])],
    });
    expect(await screen.findByText("Nothing was recorded in October.")).toBeInTheDocument();
  });

  it("a Home that cannot be loaded says so and offers to try again", async () => {
    renderApp("/", { ...SIGNED_IN, "/api/views/home": [500, { detail: "boom" }] });
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("the month's entries come from one list, eight first", async () => {
    const asked: string[] = [];
    renderApp("/", {
      ...SIGNED_IN,
      "/api/views/home": [200, home()],
      "/api/views/transactions": (url) => {
        asked.push(`${url.searchParams.get("offset") ?? ""}/${url.searchParams.get("limit") ?? ""}`);
        return [
          200,
          {
            month: "2026-11",
            is_current: true,
            rows: [row({ title: "Listed" })],
            days: [],
            total: 1,
            summary: null,
            upcoming: [],
            upcoming_total: null,
            error: null,
            applied: [],
          },
        ];
      },
    });
    expect(await screen.findByText("Listed")).toBeInTheDocument();
    expect(asked).toEqual(["0/8"]);
  });
});
