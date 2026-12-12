// A figure whose digits roll to their new value, like an odometer, when the amount changes (2026-12-12). Each digit
// keeps its real character in the page (so it reads, copies and is found by tests as ever) but drawn transparent; what
// shows is a column of 0 to 9 laid over it (Digits.module.css), moved to the digit. Digits are keyed from the right, so
// ₹980 → ₹1,020 rolls the units, tens and hundreds in place and the new thousands digit simply appears. Reduced motion
// turns the roll off (base.css).
import type { CSSProperties } from "react";

import styles from "./Digits.module.css";

export function Digits({ text }: { text: string }) {
  const chars = Array.from(text); // a formatted amount: digits, separators, a sign; nothing composed
  return (
    <>
      {chars.map((char, index) => {
        const fromRight = chars.length - index;
        return /\d/.test(char) ? (
          <span key={fromRight} className={styles.digit} style={{ "--d": char } as CSSProperties}>
            {char}
          </span>
        ) : (
          <span key={String(fromRight) + char}>{char}</span>
        );
      })}
    </>
  );
}
