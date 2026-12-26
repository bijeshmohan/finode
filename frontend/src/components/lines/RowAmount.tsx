// The amount of a row where a part has several: typed straight into the row. The one being typed is underlined. The row that takes the rest follows the total, until it is typed
// over.
import { useEffect, useRef, useState } from "react";

import { usePlaces } from "../../hooks/currency";
import { cleanAmount, type Grouping, groupAmount, tidyAmount } from "../../lib/amount";
import styles from "./Lines.module.css";

interface RowAmountProps {
  label: string;
  /** What the row comes to: typed, or the rest. */
  value: string;
  symbol: string;
  /** Takes what is left. */
  rest: boolean;
  /** It is the one being typed: it takes the focus. */
  active: boolean;
  grouping: Grouping;
  onActive: () => void;
  onChange: (value: string) => void;
}

/** 540, not 540.00. */
const short = (amount: string) => amount.replace(/\.0+$/, "");

export function RowAmount({ label, value, symbol, rest, active, grouping, onActive, onChange }: RowAmountProps) {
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
      <span className={styles.figure}>
        {shown !== "" && <span aria-hidden="true">{symbol}</span>}
        <input
          ref={input}
          aria-label={`Amount for ${label}`}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          placeholder="Amount"
          size={Math.max(shown.length, shown === "" ? 6 : 1)}
          value={shown}
          onFocus={(event) => {
            onActive();
            event.target.select();
          }}
          onChange={(event) => {
            const next = cleanAmount(event.target.value, places);
            setEmptied(next === "");
            onChange(next);
          }}
          onBlur={() => {
            setEmptied(false);
            const tidy = groupAmount(short(tidyAmount(value, places)), grouping);
            if (!rest && value !== "" && tidy !== groupAmount(value, grouping)) onChange(tidy);
          }}
        />
      </span>
    </label>
  );
}
