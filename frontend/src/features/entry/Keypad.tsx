// The Add screen's own keypad on a phone (2026-12-13, the owner's choice: a full-screen page with its own digits, as
// Cash App has), so the phone's keyboard never covers the page. Each key types into the amount as the field would.
import { Icon } from "../../components/Icon";
import styles from "./Keypad.module.css";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "back"] as const;
export type Key = (typeof KEYS)[number];

/** Whether the screen is touched rather than pointed at: there the page brings its keypad. */
export function wantsKeypad(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
}

export function Keypad({ onKey, places }: { onKey: (key: Key) => void; places: number }) {
  return (
    <div className={styles.keys} role="group" aria-label="Amount keypad">
      {KEYS.map((key) =>
        key === "." && places === 0 ? (
          <span key={key} />
        ) : (
          <button
            key={key}
            type="button"
            className={styles.key}
            aria-label={key === "back" ? "Delete a digit" : key === "." ? "Decimal point" : key}
            // The amount being typed keeps its place: leaving it would write it out whole (900.00) under the finger.
            onMouseDown={(event) => {
              event.preventDefault();
            }}
            onClick={() => {
              onKey(key);
            }}
          >
            {key === "back" ? <Icon name="backspace" /> : key}
          </button>
        ),
      )}
    </div>
  );
}
