import { cleanup, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../test/render";
import { billBars, monthBars, PeriodBars, yearUnder } from "./PeriodBars";

// The stubbed session's today is 2026-11-13.
const months = [
  "2025-11",
  "2025-12",
  ...[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((m) => `2026-${String(m).padStart(2, "0")}`),
];
const bars = monthBars(months.map((month) => ({ month, amount: "250.00" })));

describe("PeriodBars", () => {
  it("goes to a month when its bar is chosen, and only then", async () => {
    const onPick = vi.fn();
    renderInApp(<PeriodBars bars={bars} selected="2026-11" onPick={onPick} />);
    const shown = await screen.findByRole("button", { name: /^November 2026, .*250/ });
    expect(shown).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(shown);
    fireEvent.scroll(screen.getByRole("group", { name: "Months" }));
    expect(onPick).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: /^December 2025, .*250/ }));
    expect(onPick).toHaveBeenCalledWith("2025-12");
  });

  it("says the year under the first in view and where another starts, never for this year alone", () => {
    const under = (first: number) =>
      bars.slice(first, first + 6).map((_, i) => yearUnder(bars, first + i, first, "2026"));
    expect(under(0)).toEqual(["2025", "", "2026", "", "", ""]);
    expect(under(1)).toEqual(["2025", "2026", "", "", "", ""]);
    expect(under(2)).toEqual(["", "", "", "", "", ""]);
    expect(yearUnder(bars, 7, 7, "2027")).toBe("2026");
  });

  it("names a card's bills by their statement's month, and the open cycle Now", () => {
    const cycle = { start: "2026-10-16", end: "2026-11-15", current: true, spent: "90.00", statement_balance: null };
    const last = {
      start: "2026-09-16",
      end: "2026-10-15",
      current: false,
      spent: "70.00",
      statement_balance: "120.00",
    };
    expect(billBars([cycle, last])).toEqual([
      { id: "2026-10-15", name: "Oct", amount: "120.00" },
      { id: "2026-11-15", name: "Now", amount: "90.00" },
    ]);
    expect(billBars([cycle])).toEqual([]);
  });
});

describe("the bars on the screen", () => {
  const wide = () => vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(600);
  const within = (motion: string) => (
    <div data-motion={motion}>
      <PeriodBars bars={bars} selected="2026-11" onPick={vi.fn()} />
    </div>
  );

  it("grow once when their page is opened, and not on the way back to it", async () => {
    renderInApp(within("forward"));
    const row = await screen.findByRole("group", { name: "Months" });
    expect(row).toHaveAttribute("data-grow", "yes");
    // The name React listens for where, as in jsdom, animations are the browser's own prefixed ones.
    fireEvent(row, new Event("webkitAnimationEnd", { bubbles: true }));
    expect(row).not.toHaveAttribute("data-grow");
    cleanup();
    renderInApp(within("back"));
    expect(await screen.findByRole("group", { name: "Months" })).not.toHaveAttribute("data-grow");
  });

  it("bring a month from further back into view, its amount kept inside the row", async () => {
    const width = wide();
    renderInApp(<PeriodBars bars={bars} selected="2025-11" onPick={vi.fn()} />);
    const row = await screen.findByRole("group", { name: "Months" });
    expect(row.scrollLeft).toBe(0);
    expect(screen.getByRole("button", { name: /^November 2025, / }).querySelector("[class*=first]")).not.toBeNull();
    row.scrollLeft = 300;
    fireEvent.scroll(row);
    expect(screen.getByRole("button", { name: /^November 2025, / }).querySelector("[class*=first]")).toBeNull();
    width.mockRestore();
  });

  it("are not drawn when there are none", async () => {
    renderInApp(
      <>
        <p>page</p>
        <PeriodBars bars={monthBars(undefined)} selected="2026-11" onPick={vi.fn()} />
      </>,
    );
    await screen.findByText("page");
    expect(screen.queryByRole("group", { name: "Months" })).toBeNull();
  });
});
