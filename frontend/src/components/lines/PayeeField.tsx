// The payee (optional) has one place, right under the amount (the owner's choice, 2026-12-24): a "+ Payee" button, which
// turns into the field, which turns into the name, and a tap on the name opens the field again. With the chips of people
// you pay: names only, while you type; a chip fills the
// payee, never an account. After an "@", your people: choosing one names them on an expense
// or an income (a gift, nothing owed), shown in a chip with ✕ to take them off.
import { useQuery } from "@tanstack/react-query";
import { type MouseEvent, useState } from "react";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { Icon } from "../Icon";
import styles from "./Form.module.css";

interface PayeeProps {
  value: string;
  onChange: (value: string) => void;
  person: { id: string; name: string } | null;
  onPerson: (person: { id: string; name: string } | null) => void;
  /** An edit offers people only: the payee it has is not second-guessed. */
  editing: boolean;
  /** People can be named on an expense or an income only. */
  canName: boolean;
  /** Whether the field is open to type in. */
  open: boolean;
  onOpen: () => void;
  onClose: () => void;
}

/** A tap on a chip keeps the field's focus, so the field is still there when the tap lands. */
const keepFocus = (event: MouseEvent) => {
  event.preventDefault();
};

export function PayeeField({ value, onChange, person, onPerson, editing, canName, open, onOpen, onClose }: PayeeProps) {
  const api = useApi();
  // A chip just chosen: the suggestions go until something is typed again.
  const [picked, setPicked] = useState(false);
  const typed = value.trim();
  const suggestions = useQuery({
    queryKey: ["payee-suggestions", typed, editing],
    queryFn: () =>
      data(
        api.GET("/api/transactions/payee-suggestions", {
          params: { query: { payee: typed, ...(editing ? { only: "people" } : {}) } },
        }),
      ),
    enabled: open && typed !== "" && !person && !picked,
    staleTime: 30_000,
  });
  const shown = !open || picked || typed === "" ? undefined : suggestions.data;
  const names = shown?.names ?? [];
  const people = canName ? (shown?.people ?? []) : [];

  if (!open && typed === "") {
    return (
      <button type="button" className={styles.addPayee} aria-label="Add a payee" onClick={onOpen}>
        <Icon name="plus" />
        Payee
      </button>
    );
  }
  return (
    <div className={styles.payee}>
      {!open && (
        <button type="button" className={styles.payeeName} aria-label={`Payee: ${typed}`} onClick={onOpen}>
          {typed}
        </button>
      )}
      {open && (
        <label className={styles.payeeLabel}>
          <span className="sr-only">Payee</span>
          <input
            id="payee"
            type="text"
            maxLength={40}
            placeholder="Payee"
            enterKeyHint="done"
            // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the field opens because the person asked to type in it
            autoFocus
            autoComplete="off"
            autoCapitalize="words"
            value={value}
            onChange={(event) => {
              setPicked(false);
              onChange(event.target.value);
            }}
            onBlur={onClose}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== "Escape") return;
              event.preventDefault(); // Enter ends the name, it does not save the entry
              onClose();
            }}
          />
        </label>
      )}
      {person && (
        <div className={styles.chipNote}>
          <span>
            <small>
              Saved in <b>{person.name}</b>&apos;s activity. Nothing is owed.
            </small>
          </span>
          <button
            type="button"
            className={styles.linkButton}
            aria-label="Take the person off"
            onClick={() => {
              onPerson(null);
            }}
          >
            ✕
          </button>
        </div>
      )}
      {(names.length > 0 || people.length > 0) && (
        <div className={styles.chips} role="group" aria-label="People you pay">
          {names.map((name) => (
            <button
              key={name}
              type="button"
              className={styles.chip}
              onMouseDown={keepFocus}
              onClick={() => {
                setPicked(true);
                onChange(name);
                onClose();
              }}
            >
              {name}
            </button>
          ))}
          {people.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`${styles.chip} ${styles.personChip}`}
              onMouseDown={keepFocus}
              onClick={() => {
                setPicked(true);
                onChange(p.name);
                onPerson({ id: p.id, name: p.name });
                onClose();
              }}
            >
              {p.name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
