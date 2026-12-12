import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../test/render";
import { monthLabel, MonthPill, pickerYears } from "./MonthPill";

// The stubbed session's today is 2026-11-13.
async function openSheet(name: RegExp) {
  await userEvent.click(await screen.findByRole("button", { name }));
  return screen.getByRole("dialog", { name: "Choose a month" });
}

describe("MonthPill", () => {
  it("shows only the month, with no arrows, and its year only outside this year", async () => {
    renderInApp(<MonthPill month="2026-11" onChange={vi.fn()} />);
    expect(await screen.findByText("November")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /previous|next/i })).not.toBeInTheDocument();
  });

  it("picks a month of another year from the sheet", async () => {
    const onChange = vi.fn();
    renderInApp(<MonthPill month="2026-01" onChange={onChange} />);
    const sheet = await openSheet(/January 2026/);
    await userEvent.click(within(sheet).getByRole("button", { name: "2025" }));
    await userEvent.click(within(sheet).getByRole("button", { name: "December 2025" }));
    expect(onChange).toHaveBeenCalledWith("2025-12");
  });

  it("marks the shown month and this month, and greys months past max", async () => {
    renderInApp(<MonthPill month="2026-09" onChange={vi.fn()} max="2026-11" />);
    const sheet = await openSheet(/September 2026/);
    expect(within(sheet).getByRole("button", { name: "September 2026" })).toHaveAttribute("aria-pressed", "true");
    expect(within(sheet).getByRole("button", { name: "November 2026" })).toHaveAttribute("aria-current", "date");
    expect(within(sheet).getByRole("button", { name: "December 2026" })).toBeDisabled();
    expect(within(sheet).queryByRole("button", { name: "2027" })).not.toBeInTheDocument();
  });

  it("goes back to this month, offered only away from it", async () => {
    const onChange = vi.fn();
    renderInApp(<MonthPill month="2024-03" onChange={onChange} />);
    const sheet = await openSheet(/March 2024/);
    await userEvent.click(within(sheet).getByRole("button", { name: "Back to this month" }));
    expect(onChange).toHaveBeenCalledWith("2026-11");
  });

  it("offers no way back when this month is shown", async () => {
    renderInApp(<MonthPill month="2026-11" onChange={vi.fn()} />);
    const sheet = await openSheet(/November 2026/);
    expect(within(sheet).queryByRole("button", { name: "Back to this month" })).not.toBeInTheDocument();
  });
});

describe("monthLabel", () => {
  it("names the year only when it is not this year's", () => {
    expect(monthLabel("2026-12", "2026-12")).toBe("December");
    expect(monthLabel("2025-03", "2026-12")).toBe("March 2025");
    expect(monthLabel("2027-01", "2026-12")).toBe("January 2027");
  });
});

describe("pickerYears", () => {
  it("reaches back a few years and on to next year, or to max", () => {
    expect(pickerYears("2026-11", "2026-11", "2999-12")).toEqual([2021, 2022, 2023, 2024, 2025, 2026, 2027]);
    expect(pickerYears("2026-11", "2026-11", "2026-11")).toEqual([2021, 2022, 2023, 2024, 2025, 2026]);
    expect(pickerYears("2018-02", "2026-11", "2026-11")[0]).toBe(2013);
  });
});
