// The amount of a row where a part has several: typed straight into the row. The one being typed is underlined; with
// the screen's own keypad (a phone) the keys go into it. The row that takes the rest says so, until it is typed over.
import { useEffect, useRef, useState } from "react";

import { usePlaces } from "../../app/currency";
import { cleanAmount, type Grouping, groupAmount, tidyAmount } from "../../lib/amount";
import styles from "./Lines.module.css";

interface RowAmountProps {
  label: string;
  /** What the row comes to: typed, or the rest. */
  value: string;
  symbol: string;
  rest: boolean;
  /** Does not say "the rest": an envelope's row keeps its room for what the envelope has left. */
  quiet: boolean;
  /** The keypad types here. */
  active: boolean;
  keypad: boolean;
  grouping: Grouping;
  onActive: () => void;
  onChange: (value: string) => void;
}

/** 540, not 540.00. */
const short = (amount: string) => amount.replace(/\.0+$/, "");

export function RowAmount({
  label,
  value,
  symbol,
  rest,
  quiet,
  active,
  keypad,
  grouping,
  onActive,
  onChange,
}: RowAmountProps) {
  const places = usePlaces();
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!active) return;
    // The picker gives the focus back to its row as it closes: this comes after.
    const timer = setTimeout(() => input.current?.focus(), 0);
    return () => {
      clearTimeout(timer);
    };
  }, [active]);
  // The rest is worked out, so it is written the short way; what is being typed stays as typed.
  // Emptied while typing, it stays empty until the person leaves it.
  const [emptied, setEmptied] = useState(false);
  const shown = emptied ? "" : groupAmount(rest ? short(value) : value, grouping);
  return (
    <label className={active ? `${styles.rowAmount} ${styles.typing}` : styles.rowAmount}>
      {rest && !quiet && shown !== "" && <small aria-hidden="true">the rest</small>}
      <span className={styles.figure}>
        {shown !== "" && <span aria-hidden="true">{symbol}</span>}
        <input
          ref={input}
          aria-label={`Amount for ${label}`}
          type="text"
          inputMode={keypad ? "none" : "decimal"}
          autoComplete="off"
          placeholder="Amount"
          size={Math.max(shown.length, shown === "" ? 6 : 1)}
          value={shown}
          onFocus={(event) => {
            onActive();
            if (!keypad) event.target.select();
          }}
          onChange={(event) => {
            const next = cleanAmount(event.target.value, places);
            setEmptied(next === "");
            onChange(next);
          }}
          onBlur={() => {
            setEmptied(false);
            const tidy = groupAmount(short(tidyAmount(value, places)), grouping);
            if (!rest && value !== "" && tidy !== value) onChange(tidy);
          }}
        />
      </span>
    </label>
  );
}
