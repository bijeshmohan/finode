// A page's months (or a card's bills) as bars (the owner's choice, 2026-12-28; docs/developer/reference/ui-look.md, "Months
// as bars"): six at a time, swiped or scrolled sideways for older ones; a tap goes to that month. Scrolling only looks: the
// page stays on its month until a bar is chosen. There is no other way to choose a month.
import { type CSSProperties, useLayoutEffect, useRef, useState } from "react";

import type { components } from "../api/schema";
import { useCurrency, useGrouping } from "../hooks/currency";
import { useToday } from "../hooks/session";
import { monthName } from "../lib/dates";
import { formatMoney, withCurrency } from "../lib/money";
import { barShares, shortAmount } from "../lib/split";
import styles from "./PeriodBars.module.css";

/** How many are seen at a time. */
const SHOWN = 6;

export interface PeriodBar {
  /** The month ("2026-12"), or the statement date of a card's cycle. */
  id: string;
  /** "Dec", and "Now" for a card's cycle still open. */
  name: string;
  amount: string;
}

export function monthBars(months: components["schemas"]["MonthBarRead"][] | undefined): PeriodBar[] {
  return (months ?? []).map((m) => ({ id: m.month, name: monthName(m.month).slice(0, 3), amount: m.amount }));
}

/** Each bill by its statement's month; for the cycle still open, what was spent so far. */
export function billBars(cycles: components["schemas"]["CycleChoice"][]): PeriodBar[] {
  if (cycles.length < 2) return [];
  return cycles
    .map((c) => ({
      id: c.end,
      name: c.current ? "Now" : monthName(c.end).slice(0, 3),
      amount: c.statement_balance ?? c.spent,
    }))
    .reverse();
}

const yearOf = (bar: PeriodBar) => bar.id.slice(0, 4);

/** The year said under a bar: under the first in view and where another starts, and not at all while all in view are this
 * year's (the owner's choice, 2026-12-28). */
export function yearUnder(bars: PeriodBar[], i: number, first: number, thisYear: string): string {
  const bar = bars[i];
  const before = bars[i - 1];
  if (!bar || bars.slice(first, first + SHOWN).every((b) => yearOf(b) === thisYear)) return "";
  return i === first || (before && yearOf(before) !== yearOf(bar)) ? yearOf(bar) : "";
}

/** An amount wider than its bar goes over the bars beside it, but not out of the row, which would cut it. */
function edge(count: number, i: number, first: number): string {
  if (i === count - 1 || i === first + SHOWN - 1) return styles.last;
  // Fewer than six stand at the right, with room before the first.
  return i === first && count >= SHOWN ? styles.first : "";
}

export function PeriodBars({
  bars,
  selected,
  onPick,
  owed = false,
}: {
  /** Oldest first; not drawn when the only one is the one shown: there is nowhere to go. */
  bars: PeriodBar[];
  selected: string;
  onPick: (id: string) => void;
  /** Balances of what is owed (a loan), which are below zero. */
  owed?: boolean;
}) {
  const thisYear = useToday().slice(0, 4);
  const grouping = useGrouping();
  const code = useCurrency();
  const row = useRef<HTMLDivElement>(null);
  const newest = Math.max(bars.length - SHOWN, 0);
  const [first, setFirst] = useState(newest);
  const at = bars.findIndex((b) => b.id === selected);

  useLayoutEffect(() => {
    // The month shown is in view: the newest six at first, and one gone to further back (an empty month's button).
    const box = row.current;
    if (!box) return;
    const width = box.clientWidth / SHOWN;
    const now = box.dataset.placed ? Math.round(box.scrollLeft / (width || 1)) : newest;
    const next = at >= 0 && (at < now || at >= now + SHOWN) ? Math.min(Math.max(at - 2, 0), newest) : now;
    box.dataset.placed = "yes";
    box.scrollLeft = next * width;
    setFirst(next);
    // The bars grow once, when their page is opened: not when another month is chosen, nor on the way back to it
    // (`data-motion`, how the screen arrived: Layout).
    const screen = box.closest<HTMLElement>("[data-motion]");
    if (screen && !screen.dataset.barsGrown) {
      screen.dataset.barsGrown = "yes";
      if (screen.dataset.motion !== "back") box.dataset.grow = "yes";
    }
  }, [at, newest]);

  if (bars.length === 0 || (bars.length === 1 && at === 0)) return null;
  // As tall as the tallest in view.
  const seen = bars.slice(first, first + SHOWN).map((b) => b.amount);
  const shares = barShares(
    bars.map((b) => b.amount),
    seen,
    owed,
  );
  // The room for the years stays, so that nothing under the bars moves as they are scrolled.
  const years = bars.some((b) => yearOf(b) !== thisYear);
  return (
    <div
      ref={row}
      className={styles.bars}
      role="group"
      aria-label="Months"
      onAnimationEnd={(e) => delete e.currentTarget.dataset.grow}
      onScroll={(e) => {
        const box = e.currentTarget;
        const next = Math.round((box.scrollLeft * SHOWN) / (box.clientWidth || 1));
        setFirst(Math.min(Math.max(next, 0), newest));
      }}
    >
      {bars.map((bar, i) => {
        const on = bar.id === selected;
        const before = bars[i - 1];
        return (
          <button
            key={bar.id}
            type="button"
            className={before && yearOf(before) !== yearOf(bar) ? `${styles.bar} ${styles.newYear}` : styles.bar}
            aria-pressed={on}
            aria-label={`${bar.name === "Now" ? "This cycle" : `${monthName(bar.id)} ${yearOf(bar)}`}, ${withCurrency(formatMoney(bar.amount, grouping), code)}`}
            onClick={() => {
              if (!on) onPick(bar.id);
            }}
          >
            <span className={styles.plot}>
              {on && (
                <span className={`${styles.amount} ${edge(bars.length, i, first)}`}>
                  {shortAmount(bar.amount, code)}
                </span>
              )}
              <span className={styles.fill} style={{ "--share": `${String(shares[i] ?? 0)}%` } as CSSProperties} />
            </span>
            <span className={styles.name}>{bar.name}</span>
            {years && <span className={styles.year}>{yearUnder(bars, i, first, thisYear)}</span>}
          </button>
        );
      })}
    </div>
  );
}
