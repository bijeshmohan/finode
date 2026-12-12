// The month selector: just the month, "November ⌄" ("March 2025 ⌄" in another year), which opens a sheet to choose another (the owner's choice,
// 2026-12-12, replacing the ‹ › arrows): years as chips, the months in a grid, and a way back to this month.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { useToday } from "../app/session";
import { Icon } from "./Icon";
import styles from "./MonthPill.module.css";
import { Sheet } from "./Sheet";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const;
const FULL = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
] as const;
/** How many years before this one (or the chosen one) the year chips reach back. */
const YEARS_BACK = 5;

/** `YYYY-MM` moved by `step` months. */
export function shiftMonth(month: string, step: number): string {
  const [year = 0, number = 1] = month.split("-").map(Number);
  const index = year * 12 + (number - 1) + step;
  return `${String(Math.floor(index / 12)).padStart(4, "0")}-${String((index % 12) + 1).padStart(2, "0")}`;
}

/** "December", with the year only when it is not this year's: "March 2025" (the owner's choice, 2026-12-12; the
 * same on iOS and Android). */
export function monthLabel(month: string, thisMonth: string): string {
  const name = FULL[Number(month.slice(5, 7)) - 1] ?? month;
  return month.slice(0, 4) === thisMonth.slice(0, 4) ? name : `${name} ${month.slice(0, 4)}`;
}

/** The years the sheet offers, oldest first: a few before this year (or the chosen one, if earlier), up to the last
 * one `max` allows, or the year after this one (or the chosen one) when nothing stops it. */
export function pickerYears(month: string, thisMonth: string, max: string): number[] {
  const chosen = Number(month.slice(0, 4));
  const now = Number(thisMonth.slice(0, 4));
  const first = Math.max(1900, Math.min(chosen, now) - YEARS_BACK);
  const last = Math.min(Number(max.slice(0, 4)), Math.max(chosen, now + 1));
  const years: number[] = [];
  for (let year = first; year <= last; year += 1) years.push(year);
  return years;
}

interface MonthPillProps {
  month: string;
  onChange: (month: string) => void;
  max?: string;
}

export function MonthPill({ month, onChange, max = "2999-12" }: MonthPillProps) {
  const thisMonth = useToday().slice(0, 7);
  const [open, setOpen] = useState(false);
  const [year = "", number = "1"] = month.split("-");
  return (
    <>
      <button
        type="button"
        className={styles.pill}
        aria-haspopup="dialog"
        aria-label={`${FULL[Number(number) - 1] ?? ""} ${year}: choose a month`}
        onClick={() => {
          setOpen(true);
        }}
      >
        <span>{monthLabel(month, thisMonth)}</span>
        <span className={styles.caret}>
          <Icon name="caret" />
        </span>
      </button>
      {createPortal(
        <Sheet
          open={open}
          onClose={() => {
            setOpen(false);
          }}
          title="Choose a month"
        >
          {open && (
            <MonthChoice
              month={month}
              thisMonth={thisMonth}
              max={max}
              onPick={(picked) => {
                setOpen(false);
                if (picked !== month) onChange(picked);
              }}
            />
          )}
        </Sheet>,
        // On the page itself, so the sheet takes nothing from the hero's top row (its capitals and letter spacing).
        document.body,
      )}
    </>
  );
}

function MonthChoice({
  month,
  thisMonth,
  max,
  onPick,
}: {
  month: string;
  thisMonth: string;
  max: string;
  onPick: (month: string) => void;
}) {
  const [shown, setShown] = useState(Number(month.slice(0, 4)));
  const years = pickerYears(month, thisMonth, max);
  const chosenChip = useRef<HTMLButtonElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // The chosen year in view: the row starts years back. jsdom has no scrollIntoView.
    // After the sheet has opened (its dialog is shown once this has run).
    const frame = requestAnimationFrame(() => {
      const chip = chosenChip.current;
      if (chip && "scrollIntoView" in chip) chip.scrollIntoView({ block: "nearest", inline: "center" });
      // Focus starts on the shown month (else the first one that can be picked), not on the oldest year.
      grid.current
        ?.querySelector<HTMLButtonElement>('[aria-pressed="true"], button:enabled')
        ?.focus({ preventScroll: true });
    });
    return () => {
      cancelAnimationFrame(frame);
    };
  }, []);
  const label = (y: number) => String(y).padStart(4, "0");
  return (
    <div className={styles.choice}>
      {/* Not a stop of its own for the keyboard: its chips are. */}
      <div className={styles.years} role="group" aria-label="Year" tabIndex={-1}>
        {years.map((y) => (
          <button
            key={y}
            ref={y === shown ? chosenChip : undefined}
            type="button"
            className={styles.year}
            aria-pressed={y === shown}
            onClick={() => {
              setShown(y);
            }}
          >
            {label(y)}
          </button>
        ))}
      </div>
      <div ref={grid} className={styles.grid} role="group" aria-label={`Months of ${label(shown)}`}>
        {MONTHS.map((name, index) => {
          const value = `${label(shown)}-${String(index + 1).padStart(2, "0")}`;
          return (
            <button
              key={name}
              type="button"
              className={styles.month}
              aria-label={`${FULL[index] ?? name} ${label(shown)}`}
              aria-pressed={value === month}
              aria-current={value === thisMonth ? "date" : undefined}
              disabled={value > max || value < "1900-01"}
              onClick={() => {
                onPick(value);
              }}
            >
              {name}
            </button>
          );
        })}
      </div>
      {month !== thisMonth && thisMonth <= max && (
        <button
          type="button"
          className={styles.back}
          onClick={() => {
            onPick(thisMonth);
          }}
        >
          Back to this month
        </button>
      )}
    </div>
  );
}
