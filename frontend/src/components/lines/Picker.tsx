// Choosing an account, a category or a contact: our own sheet, the same on
// iOS and Android. The groups are headed by their type; a search lists the matches with their group under each name;
// each shows its balance; the chosen one is bold and the other side's choice is greyed.
import { type ReactNode, useState } from "react";

import { useGrouping } from "../../hooks/currency";
import { Sheet } from "../Sheet";
import { formatMoney } from "../../lib/money";
import { CategoryIcon } from "../CategoryIcon";
import styles from "./Picker.module.css";
import type { PickGroup } from "./queries";

interface PickerProps {
  open: boolean;
  title: string;
  groups: PickGroup[];
  value: string | null;
  onChange: (id: string | null) => void;
  onClose: () => void;
  /** The choice on the other side of the entry: not offered again here. */
  otherSide?: string | null;
  /** When the row may name nothing, the label of that first choice ("No category"). */
  clearable?: string;
  /** Choices taken elsewhere on this side: not offered again, but for ticking (Select). */
  taken?: string[];
  /** The names of the sheet's search field; "Search or add new" where a new one can be made from what was typed. */
  searchLabel?: string;
  /** A word after each option's figure ("120 left", on Move money). */
  suffix?: string;
  /** What an option holds, drawn by the caller (an envelope's "₹6,000 left"). */
  figure?: (option: PickGroup["options"][number]) => ReactNode;
  /** Offer to make a new one ("＋ New account"): what is made, and what to do when it is pressed. */
  onNew?: { noun: "account" | "category" | "envelope"; open: (name: string) => void };
  /** Offer "Select" to choose several accounts for one side (2026-12-15): their ids, in the order of the list. */
  onMany?: (ids: string[]) => void;
  /** Start choosing several at once, with these ticked (a side that already has several). */
  startTicked?: string[] | undefined;
}

/** A group's heading as shown: the server's Expenses and Income groups hold the categories (the title stays the key). */
const heading = (title: string) =>
  title === "Expenses" ? "Expense categories" : title === "Income" ? "Income categories" : title;

export function Picker({
  open,
  title,
  groups,
  value,
  onChange,
  onClose,
  otherSide = null,
  taken = [],
  searchLabel = "Search",
  clearable,
  suffix,
  figure,
  onNew,
  onMany,
  startTicked,
}: PickerProps) {
  const grouping = useGrouping();
  const [search, setSearch] = useState("");
  // Choosing several (only after "Select"): the ids ticked so far.
  const [ticked, setTicked] = useState<string[] | null>(startTicked ?? null);
  const order = groups.flatMap((g) => g.options.map((o) => o.id));
  const wanted = search.trim().toLowerCase();
  const shown = wanted
    ? groups
        .map((g) => ({ ...g, options: g.options.filter((o) => o.label.toLowerCase().includes(wanted)) }))
        .filter((g) => g.options.length > 0)
    : groups;
  // A name typed that nothing has: the new one can start with it.
  const matched = !wanted || shown.length > 0;
  const choose = (id: string | null) => {
    setSearch("");
    onChange(id);
    onClose();
  };

  const tick = (id: string) => {
    setTicked((now) => {
      const was = now ?? [];
      return was.includes(id) ? was.filter((t) => t !== id) : [...was, id];
    });
  };
  const done = () => {
    const chosen = order.filter((id) => ticked?.includes(id));
    setSearch("");
    setTicked(null);
    if (chosen.length === 1 && !startTicked) onChange(chosen[0] ?? null);
    else onMany?.(chosen);
    onClose();
  };

  return (
    <Sheet open={open} onClose={onClose} title={ticked ? `${String(ticked.length)} selected` : title}>
      {onMany && (
        <div className={styles.selectBar}>
          {ticked ? (
            <button
              type="button"
              className={styles.selectDone}
              disabled={ticked.length === 0 && !startTicked}
              onClick={done}
            >
              Done
            </button>
          ) : (
            <button
              type="button"
              className={styles.select}
              onClick={() => {
                setTicked([...taken, ...(value !== null && value !== otherSide ? [value] : [])]);
              }}
            >
              Select
            </button>
          )}
        </div>
      )}
      <input
        type="search"
        className={styles.search}
        placeholder={searchLabel}
        aria-label={searchLabel}
        autoComplete="off"
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
        }}
      />
      <div className={styles.list}>
        {clearable !== undefined && !wanted && (
          <button
            type="button"
            className={styles.option}
            aria-pressed={value === null}
            onClick={() => {
              choose(null);
            }}
          >
            <span className={styles.name}>{clearable}</span>
          </button>
        )}
        {shown.map((group) => (
          <section key={group.title}>
            {!wanted && <h3 className={styles.groupTitle}>{heading(group.title)}</h3>}
            {group.options.map((option) => (
              <button
                key={option.id}
                type="button"
                className={styles.option}
                aria-pressed={ticked ? ticked.includes(option.id) : option.id === value}
                disabled={option.id === otherSide || (!ticked && taken.includes(option.id))}
                // A tap keeps the search field's focus, so the sheet (and the keyboard) do not jump.
                onMouseDown={(event) => {
                  event.preventDefault();
                }}
                onClick={() => {
                  if (ticked) tick(option.id);
                  else choose(option.id);
                }}
              >
                {ticked && <span className={styles.tick} aria-hidden="true" />}
                {option.icon && (
                  <span className={styles.icon}>
                    <CategoryIcon name={option.icon} />
                  </span>
                )}
                <span className={styles.name}>
                  {option.label}
                  {wanted && <small className={styles.under}>{heading(group.title)}</small>}
                </span>
                {figure
                  ? figure(option)
                  : option.balance !== null && (
                      <span className={styles.balance}>
                        {formatMoney(option.balance, grouping)}
                        {suffix ? ` ${suffix}` : ""}
                      </span>
                    )}
              </button>
            ))}
          </section>
        ))}
        {!matched && (!onNew || ticked) && <p className={styles.noMatch}>No match for “{search.trim()}”.</p>}
        {onNew && !ticked && (
          <button
            type="button"
            className={styles.option}
            onClick={() => {
              setSearch("");
              onClose();
              onNew.open(matched ? "" : search.trim());
            }}
          >
            <span className={styles.name}>
              {matched ? `＋ New ${onNew.noun}` : `＋ New ${onNew.noun} “${search.trim()}”`}
            </span>
          </button>
        )}
      </div>
    </Sheet>
  );
}
