// Small parts every page draws with, each in the state no page's own test brings about.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderInApp, SIGNED_IN } from "../test/render";
import { CalcPanel } from "./CalcInfo";
import { EmptyMonth, EmptyPeriod } from "./EmptyPeriod";
import { Figure } from "./Figure";
import { FactLine } from "./PageHero";
import { BarSlotProvider, InBar, InBarActions } from "./TopBar";
import { WithOptions } from "./WithOptions";

const inCurrency = (currency: string | null): Answers => ({
  ...SIGNED_IN,
  "/api/profile/": [200, { first_name: "Ada", default_currency: currency }],
});

describe("the large figure", () => {
  it("has the ₹ before it, or another currency's code after it", async () => {
    renderInApp(<Figure value="-5" />, inCurrency("USD"));
    expect((await screen.findByText("USD")).parentElement).toHaveTextContent("−5 USD");
    cleanup();
    renderInApp(<Figure value="7" />, inCurrency("INR"));
    expect((await screen.findByText("₹")).parentElement).toHaveTextContent("₹7");
  });
});

describe("how a figure is worked out", () => {
  it("takes from it what is below zero, whatever sign its line has", async () => {
    renderInApp(
      <CalcPanel
        totalLabel="Left"
        total="55"
        note="Up to today."
        lines={[
          { label: "Opening", amount: "100", sign: "" },
          { label: "Refunds", amount: "-20", sign: "+" },
          { label: "Spent", amount: "30", sign: "−" },
          { label: "Taken back", amount: "-5", sign: "−" },
        ]}
      />,
    );
    const line = (label: string) => screen.getByText(label).closest("p");
    await screen.findByText("Opening");
    expect(line("Opening")?.className).not.toMatch(/plus|minus/);
    expect(line("Refunds")?.className).toMatch(/minus/);
    expect(line("Refunds")).toHaveTextContent("20");
    expect(line("Refunds")).not.toHaveTextContent("-20");
    expect(line("Spent")?.className).toMatch(/minus/);
    expect(line("Taken back")?.className).toMatch(/plus/);
  });
});

describe("a time with nothing in it", () => {
  const at = { title: "Nothing", there: null };

  it("says where the nearest entry is, before it or after", async () => {
    renderInApp(
      <>
        <EmptyPeriod {...at} nearest="2026-11-10" start="2026-10-01" current={false} />
        <EmptyPeriod {...at} nearest="2026-09-10" start="2026-11-01" current noun="entry" of="goa-trip" />
        <EmptyPeriod {...at} nearest="2026-08-10" start="2026-10-01" current={false} />
      </>,
    );
    expect(await screen.findByText(/^The first transaction was on/)).toBeInTheDocument();
    expect(screen.getByText(/^The last goa-trip entry was on/)).toBeInTheDocument();
    expect(screen.getByText(/^The last one before it was on/)).toBeInTheDocument();
  });

  it("leads to the nearest month", async () => {
    renderInApp(<EmptyMonth month="2026-11" nearest="2026-09-10" address={(month) => `/tags?month=${month}`} />);
    expect(await screen.findByRole("link", { name: "Go to September" })).toHaveAttribute("href", "/tags?month=2026-09");
  });
});

describe("the quiet line under a figure", () => {
  it("marks a bill that is due and money that came in", () => {
    render(
      <FactLine
        facts={[
          { figure: "₹500", words: "in", came: true },
          { words: "Due tomorrow", tone: "warn" },
        ]}
      />,
    );
    expect(screen.getByText("Due tomorrow").className).toMatch(/warn/);
    expect(screen.getByText("₹500").className).toMatch(/came/);
  });
});

describe("what a page puts in the top bar", () => {
  const page = (
    <>
      <InBar>title</InBar>
      <InBarActions>menu</InBarActions>
    </>
  );
  it("is drawn in place with no bar around it, and waits for a bar that is not there yet", () => {
    const alone = render(page);
    expect(alone.container).toHaveTextContent("titlemenu");
    alone.unmount();
    const early = render(
      <BarSlotProvider slot={null} actions={null}>
        {page}
      </BarSlotProvider>,
    );
    expect(early.container).toBeEmptyDOMElement();
  });
});

describe("a sign-in page that cannot ask what the server offers", () => {
  it("says so and asks again", async () => {
    const answers: Answers = { ...SIGNED_IN, "/api/auth/options": new TypeError("Failed to fetch") };
    renderInApp(<WithOptions>{() => <p>form</p>}</WithOptions>, answers);
    const again = await screen.findByRole("button", { name: "Try again" });
    answers["/api/auth/options"] = [200, {}];
    await userEvent.click(again);
    expect(await screen.findByText("form")).toBeInTheDocument();
  });
});
