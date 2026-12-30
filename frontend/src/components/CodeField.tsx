// The six digits an authenticator app shows: one field, drawn as six boxes. The field itself lies over them unseen, so
// pasting, the phone's own suggestion of the code and screen readers work as in any other.
import { useState } from "react";

import styles from "./CodeField.module.css";

export const CODE_LENGTH = 6;

interface CodeFieldProps {
  label: string;
  value: string;
  onChange: (code: string) => void;
  /** The field the screen starts in. */
  startHere?: boolean;
}

export function CodeField({ label, value, onChange, startHere = false }: CodeFieldProps) {
  const [focused, setFocused] = useState(false);
  return (
    <div className={styles.field}>
      {Array.from({ length: CODE_LENGTH }, (_, place) => (
        <span
          key={place}
          aria-hidden="true"
          className={styles.box}
          data-next={focused && place === Math.min(value.length, CODE_LENGTH - 1) ? true : undefined}
        >
          {value[place] ?? ""}
        </span>
      ))}
      <input
        className={styles.input}
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        aria-label={label}
        value={value}
        // The one field of its screen.
        // eslint-disable-next-line jsx-a11y-x/no-autofocus
        autoFocus={startHere}
        onFocus={() => {
          setFocused(true);
        }}
        onBlur={() => {
          setFocused(false);
        }}
        onChange={(event) => {
          onChange(event.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH));
        }}
      />
    </div>
  );
}
