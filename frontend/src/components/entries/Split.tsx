// Splitting one part of an entry (2026-12-20): its categories (what the money was for, adding up to the expense or
// income) or its envelopes (which part of the budget paid, up to what crossed the budget's edge). A row per category or
// envelope with its amount; the line under says what is left. What is not in a row waits: on the root for categories,
// in Unallocated for envelopes. It takes the place of the details while open, and Save puts the whole split.
import { useId, useState } from "react";

import { messageOf } from "../../api/messages";
import { useGrouping, usePlaces, useSignedMoney } from "../../hooks/currency";
import { AmountField } from "../AmountField";
import { EmptyAction, EmptyState } from "../EmptyState";
import { CategoryIconTile } from "../CategoryIcon";
import form from "../Forms.module.css";
import { Icon } from "../Icon";
import { QuickAdd } from "../lines/QuickAdd";
import { allocation, positive } from "../../lib/split";
import type { Part } from "./queries";
import styles from "./Split.module.css";

export interface Choice {
  id: string;
  name: string;
  /** A category's icon; an envelope has none (2026-12-23). */
  icon?: string | undefined;
  tint?: string | null | undefined;
  /** A second line (what is in an envelope). */
  sub?: string | undefined;
}

interface Row extends Part {
  choice: Choice;
}

interface SplitProps {
  what: "categories" | "envelopes";
  /** The whole that the rows share: the expense or income, or what crossed the budget's edge. */
  total: string;
  /** What the whole is ("left the budget", "in all"). */
  totalNote: string;
  /** What a first envelope made from here is for, and what becomes of the money. */
  firstEnvelope?: string;
  parts: { id: string; amount: string }[];
  choices: Choice[];
  saving: boolean;
  error: unknown;
  onSave: (parts: Part[]) => void;
  onBack: () => void;
}

export function Split({
  what,
  total,
  totalNote,
  firstEnvelope,
  parts,
  choices,
  saving,
  error,
  onSave,
  onBack,
}: SplitProps) {
  const cash = useSignedMoney();
  const grouping = useGrouping();
  const places = usePlaces();
  const id = useId();
  const byId = new Map(choices.map((c) => [c.id, c]));
  const [rows, setRows] = useState<Row[]>(() =>
    parts.flatMap((p) => {
      const choice = byId.get(p.id);
      return choice ? [{ id: p.id, amount: p.amount, choice }] : [];
    }),
  );
  const [adding, setAdding] = useState(rows.length === 0);
  const [making, setMaking] = useState(false);
  const state = allocation(
    total,
    rows.map((r) => r.amount),
    places,
  );
  const noun = what === "categories" ? "category" : "envelope";
  const money = (value: string) => cash(value, "");
  const left = state.left.startsWith("-") ? state.left.slice(1) : state.left;
  const free = choices.filter((c) => !rows.some((r) => r.id === c.id));

  const add = (choice: Choice) => {
    setRows((now) => [...now, { id: choice.id, amount: positive(state.left) ? state.left : "", choice }]);
    setAdding(false);
  };

  const head = (
    <div className={styles.editorHead}>
      <button type="button" className={styles.back} aria-label="Back to the entry" onClick={onBack}>
        <Icon name="back" />
      </button>
      <h2>{what === "categories" ? "Categories" : "Envelopes"}</h2>
      <p>
        {money(total)} {totalNote}
      </p>
    </div>
  );
  // No envelope to file it in: the first one is made here, and takes the whole of it. While its form is open this stays,
  // though the envelopes are read again with the new one in them: the form still has to say which it made.
  if (what === "envelopes" && (making || (choices.length === 0 && rows.length === 0)))
    return (
      <>
        {head}
        <EmptyState
          icon="mail"
          title="No envelopes yet"
          compact
          action={
            <EmptyAction
              onClick={() => {
                setMaking(true);
              }}
            >
              New envelope
            </EmptyAction>
          }
        >
          {firstEnvelope}
        </EmptyState>
        {making && (
          <QuickAdd
            making={{ what: "envelope" }}
            accountTypes={[]}
            onMade={(made, name) => {
              add({ id: made, name });
            }}
            onClose={() => {
              setMaking(false);
            }}
          />
        )}
      </>
    );

  return (
    <>
      {head}
      <div className={styles.part}>
        {rows.map((r, i) => (
          <div key={r.id} className={styles.editRow}>
            {r.choice.icon !== undefined && <CategoryIconTile name={r.choice.icon} tint={r.choice.tint} />}
            <span className={styles.cardText}>
              <b>{r.choice.name}</b>
              {r.choice.sub && <span>{r.choice.sub}</span>}
            </span>
            <AmountField
              id={`${id}-${String(i)}`}
              label={`Amount for ${r.choice.name}`}
              value={r.amount}
              onChange={(value) => {
                setRows((now) => now.map((x) => (x.id === r.id ? { ...x, amount: value } : x)));
              }}
              places={places}
              grouping={grouping}
            />
            <button
              type="button"
              className={styles.remove}
              aria-label={`Take out ${r.choice.name}`}
              onClick={() => {
                setRows((now) => now.filter((x) => x.id !== r.id));
              }}
            >
              <Icon name="close" />
            </button>
          </div>
        ))}
        {free.length > 0 && (
          <button
            type="button"
            className={styles.add}
            aria-expanded={adding}
            onClick={() => {
              setAdding((now) => !now);
            }}
          >
            <Icon name="plus" />
            Add {what === "categories" ? "a category" : "an envelope"}
          </button>
        )}
        {adding && (
          <div
            className={styles.choices}
            role="group"
            aria-label={`Choose ${what === "categories" ? "a category" : "an envelope"}`}
          >
            {free.map((c) => (
              <button
                key={c.id}
                type="button"
                className={c.icon === undefined ? `${styles.choice} ${styles.bare}` : styles.choice}
                onClick={() => {
                  add(c);
                }}
              >
                {c.icon !== undefined && <CategoryIconTile name={c.icon} tint={c.tint} />}
                {c.name}
              </button>
            ))}
          </div>
        )}
        {choices.length === 0 && what === "categories" && (
          <p className={styles.note}>No {what} yet: add one from the Categories page.</p>
        )}
      </div>
      <p
        className={`${styles.state} ${state.balanced ? styles.ok : state.over ? styles.over : ""}`.trim()}
        role="status"
      >
        {state.balanced
          ? what === "categories"
            ? `All ${money(total)} has a category`
            : `All ${money(total)} is in envelopes`
          : state.over
            ? `${money(left)} more than the ${what === "categories" ? "entry" : "money that crossed"}`
            : what === "categories"
              ? `${money(left)} with no category yet`
              : `${money(left)} not in an ${noun} yet`}
      </p>
      {error !== null && error !== undefined && (
        <p className={form.error} role="alert">
          {messageOf(error)}
        </p>
      )}
      <button
        type="button"
        className={`${form.primary} ${styles.save}`}
        disabled={saving || state.over}
        onClick={() => {
          onSave(rows.filter((r) => positive(r.amount)).map((r) => ({ id: r.id, amount: r.amount })));
        }}
      >
        Save
      </button>
    </>
  );
}
