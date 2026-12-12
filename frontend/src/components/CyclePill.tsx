// A card's billing cycle selector: the cycle's days, "2 Nov – 1 Dec ⌄", drawn like the month pill, which open a sheet
// listing every cycle with what it billed (the owner's choice, 2026-12-12, replacing the ‹ › arrows).
import { useState } from "react";
import { createPortal } from "react-dom";

import type { components } from "../api/schema";
import { useCurrency, useGrouping } from "../app/currency";
import { useToday } from "../app/session";
import { shortDate } from "../lib/dates";
import { formatMoney, withCurrency } from "../lib/money";
import { Icon } from "./Icon";
import styles from "./MonthPill.module.css";
import { Sheet } from "./Sheet";

export type CycleChoice = components["schemas"]["CycleChoice"];

/** "2 Nov – 1 Dec", and for the current cycle "16 Nov – Today" rather than a day still to come. */
export function cycleLabel(cycle: { start: string; end: string; current: boolean }, today: string): string {
  return `${shortDate(cycle.start, today)} – ${cycle.current ? "Today" : shortDate(cycle.end, today)}`;
}

interface CyclePillProps {
  /** The cycle shown, by its statement date. */
  end: string;
  label: string;
  cycles: CycleChoice[];
  onPick: (cycle: CycleChoice) => void;
}

export function CyclePill({ end, label, cycles, onPick }: CyclePillProps) {
  const today = useToday();
  const grouping = useGrouping();
  const code = useCurrency();
  const [open, setOpen] = useState(false);
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <>
      <button
        type="button"
        className={styles.pill}
        aria-haspopup="dialog"
        aria-label={`${label}: choose a cycle`}
        onClick={() => {
          setOpen(true);
        }}
      >
        <span>{label}</span>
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
          title="Choose a cycle"
        >
          {open && (
            <ul className={styles.cycles}>
              {cycles.map((cycle) => (
                <li key={cycle.end}>
                  <button
                    type="button"
                    className={styles.cycle}
                    aria-pressed={cycle.end === end}
                    onClick={() => {
                      setOpen(false);
                      if (cycle.end !== end) onPick(cycle);
                    }}
                  >
                    <span>
                      <b>{cycleLabel(cycle, today)}</b>
                      <small>
                        {cycle.statement_balance === null
                          ? `This cycle · ${money(cycle.spent)} spent so far`
                          : `Statement ${money(cycle.statement_balance)}`}
                      </small>
                    </span>
                    {cycle.end === end && (
                      <span className={styles.tick}>
                        <Icon name="check" label="Shown" />
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Sheet>,
        // On the page itself, so the sheet takes nothing from the hero's top row (its capitals and letter spacing).
        document.body,
      )}
    </>
  );
}
