import { describe, expect, it } from "vitest";

import { dateCases } from "./cases";
import { closedDay, cycleLabel, dateChip, friendlyDate, monthLabel, monthName, shortDate } from "./dates";

describe("days are written as the server writes them, against the server's today", () => {
  it.each(dateCases.friendlyDate)("friendlyDate(%s, today %s) → %s", (day, today, expected) => {
    expect(friendlyDate(day, today)).toBe(expected);
  });
  it("a closed day is written with its year, two figures for the day", () => {
    expect(closedDay("2026-11-05")).toBe("05 Nov 2026");
  });

  it.each(dateCases.shortDate)("shortDate(%s, today %s) → %s", (day, today, expected) => {
    expect(shortDate(day, today)).toBe(expected);
  });
  it.each(dateCases.dateChip)("dateChip(%s, today %s) → %s", (day, today, expected) => {
    expect(dateChip(day, today)).toBe(expected);
  });

  it("ignores the device's own clock and time zone", () => {
    const zone = process.env.TZ;
    process.env.TZ = "Pacific/Kiritimati"; // UTC+14: already tomorrow for most of the world
    try {
      expect(friendlyDate("2026-11-13", "2026-11-13")).toBe("Today");
      expect(shortDate("2026-01-01", "2026-01-01")).toBe("1 Jan");
    } finally {
      process.env.TZ = zone;
    }
  });
});

describe("a page says its month or its card's cycle", () => {
  it("names a month with its year only outside this year", () => {
    expect(monthLabel("2026-12", "2026-12")).toBe("December");
    expect(monthLabel("2025-03", "2026-12")).toBe("March 2025");
    expect(monthLabel("2027-01", "2026-12")).toBe("January 2027");
  });
  it("ends the open cycle today", () => {
    expect(cycleLabel({ start: "2026-11-02", end: "2026-12-01", current: false }, "2026-12-12")).toBe("2 Nov – 1 Dec");
    expect(cycleLabel({ start: "2026-12-02", end: "2027-01-01", current: true }, "2026-12-12")).toBe("2 Dec – Today");
  });
});

describe("what is not a day or a month", () => {
  it("a day written any other way is refused, not guessed", () => {
    expect(() => friendlyDate("13/11/2026", "2026-11-13")).toThrow("not a day: 13/11/2026");
  });
  it("a month past December has no name", () => {
    expect(monthName("2026-13")).toBe("");
    expect(shortDate("2026-13-01", "2026-11-13")).not.toContain("undefined");
  });
});
