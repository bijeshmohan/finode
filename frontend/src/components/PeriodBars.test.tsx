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

  it("is there with a single month only when another is shown", async () => {
    const one = monthBars([{ month: "2026-11", amount: "5.00" }]);
    renderInApp(<PeriodBars bars={one} selected="2026-02" onPick={vi.fn()} />);
    expect(await screen.findByRole("button", { name: /^November 2026, / })).toHaveAttribute("aria-pressed", "false");
    cleanup();
    renderInApp(
      <>
        <PeriodBars bars={one} selected="2026-11" onPick={vi.fn()} />
        <p>Drawn</p>
      </>,
    );
    expect(await screen.findByText("Drawn")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Months" })).not.toBeInTheDocument();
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
