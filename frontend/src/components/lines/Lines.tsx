// What the Add screen is about (the owner's choice, 2026-12-25, the form): the amount with the payee under it, then one
// card with a labelled part for the accounts, what it was for (Category) and which envelopes paid (Envelope), as on the
// entry's own page. Each is chosen in our own picker, with "＋ New" to make one on the way. Categories and envelopes are optional: what is left out waits in To sort.
// All the arithmetic is worked out from what was typed (layout.ts); the server decides what the choices record.
import { type ReactNode, useId, useState } from "react";
import { createPortal } from "react-dom";

import { useCurrency, useGrouping, usePlaces, useSignedMoney, useSymbol } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { shortDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { allocation, differs, envelopeAfter, positive } from "../../lib/split";
import { AmountField } from "../AmountField";
import { CategoryIcon, CategoryIconTile } from "../CategoryIcon";
import { Icon } from "../Icon";
import {
  chosen,
  isCategorySide,
  KINDS,
  type Kind,
  keepsChoice,
  offered,
  screenOrder,
  type Side,
  usualOn,
  withContact,
} from "./kinds";
import {
  asDrawn,
  type EnvelopeOption,
  type Layout,
  type LinesState,
  type Part,
  type PartRow,
  withRows,
} from "./layout";
import styles from "./Lines.module.css";
import { Picker } from "./Picker";
import pick from "./Picker.module.css";
import { QuickAdd, type QuickKind } from "./QuickAdd";
import type { AccountTypeOption, PickGroup, UsualAccounts } from "./queries";
import { RowAmount } from "./RowAmount";
import { OPEN, restIndex, type RowState, withAmount, withChoice, withTicked } from "./rows";

type Update<S> = (next: (now: S) => S) => void;

/** The row whose amount is being typed; none: the entry's own. */
export type Typing = { part: Part; key: string } | null;

/** What "＋ New" makes on a side: a category where the side lists categories, else an account under its first root. */
function quickKind(kind: Kind, part: Part): QuickKind {
  if (part === "envelopes") return { what: "envelope" };
  const root = KINDS[kind][part].roots?.[0] ?? (part === "debit" ? "Expenses" : "Assets");
  if (root === "Expenses") return { what: "category", kind: "expense" };
  if (root === "Income") return { what: "category", kind: "income" };
  return { what: "account", root };
}

const isNothing = (amount: string) => amount !== "" && !positive(amount);

const other = (side: Side): Side => (side === "credit" ? "debit" : "credit");

/** The state with another kind: what the new kind does not offer is unchosen, its envelopes with it. Between an expense
 * and an income the account goes along: it was paid from, and is now paid into. */
export function withKindChosen<S extends LinesState>(now: S, kind: Kind, groups: PickGroup[]): S {
  if (now.kind === "expense" && kind === "income")
    return { ...now, kind, credit: [], debit: now.credit, envelopes: [], typedFor: {} };
  if (now.kind === "income" && kind === "expense")
    return { ...now, kind, credit: now.debit, debit: [], envelopes: [], typedFor: {} };
  const keep = (side: Side): RowState[] => now[side].filter((r) => keepsChoice(kind, side, r.choice, groups));
  return { ...now, kind, credit: keep("credit"), debit: keep("debit"), envelopes: [] };
}

/** The state with its sides turned round. */
export function swapped<S extends LinesState>(now: S): S {
  // The envelopes go: the money crosses the other way now.
  return { ...now, credit: now.debit, debit: now.credit, envelopes: [] };
}

/** How big the amount is: as big as fits (a comma counts about half), and smaller where many rows need the room. */
function sizeOf(total: string, dense: boolean): string {
  const width = total.replace(/[,.]/g, "").length + 0.4 * (total.match(/[,.]/g) ?? []).length;
  return `${String(Math.min(dense ? 2.875 : 3.75, 26 / Math.max(width, 1)))}rem`;
}

interface LinesProps<S extends LinesState> {
  state: S;
  update: Update<S>;
  /** The state worked out: rows, amounts, what the envelopes can cover. */
  laid: Layout;
  groups: PickGroup[];
  envelopes: EnvelopeOption[];
  accountTypes: AccountTypeOption[];
  /** The accounts usually picked: a side that has none yet offers them in one tap. */
  usual: UsualAccounts;
  typing: Typing;
  onTyping: (row: Typing) => void;
  /** Whether the amount takes the focus at once. */
  autoFocus?: boolean;
  /** The rows are not drawn (an income's Split says both sides itself). */
  hideSides?: boolean;
  /** Drawn in the card after the accounts (who shares a bill). */
  shared?: ReactNode;
  /** Drawn at the top of a second card, which then holds the envelopes too (where money with a contact is kept). */
  budget?: ReactNode;
  /** Drawn right under the amount (the payee, and what else was said). */
  afterTotal?: ReactNode;
  /** Drawn after the rows (what a person or a shared income asks). */
  below?: ReactNode;
}

export function Lines<S extends LinesState>({
  state,
  update,
  laid,
  groups,
  envelopes,
  accountTypes,
  usual,
  typing,
  onTyping,
  autoFocus = false,
  hideSides = false,
  shared,
  budget,
  afterTotal,
  below,
}: LinesProps<S>) {
  const grouping = useGrouping();
  const places = usePlaces();
  const symbol = useSymbol();
  const code = useCurrency();
  const today = useToday();
  const cash = useSignedMoney();
  const money = (value: string) => cash(value, "");
  const [picking, setPicking] = useState<{ part: Part; key: string } | null>(null);
  const [making, setMaking] = useState<{ part: Part; key: string; kind: QuickKind; name: string } | null>(null);
  const base = useId();

  const setRows = (part: Part, next: (rows: RowState[]) => RowState[]) => {
    update((now) => withRows(now, part, laid, next));
  };
  const choose = (part: Part, key: string, id: string | null) => {
    /* v8 ignore else -- @preserve: only an empty choice is null, and this picker offers none */
    if (id !== null) setRows(part, (rows) => withChoice(rows, key, id));
  };

  const titleOf = (part: Part) => (part === "envelopes" ? "Envelope" : KINDS[state.kind][part].title);
  const isFiling = (part: Part) => part === "envelopes" || isCategorySide(state.kind, part);
  const nameOf = (part: Part, id: string | null) =>
    part === "envelopes" ? (envelopes.find((e) => e.id === id)?.label ?? null) : (chosen(id, groups)?.label ?? null);

  /** What an envelope holds after this entry: "₹4,260 left", or how much it would be short. */
  const holds = (row: PartRow) => {
    const envelope = envelopes.find((e) => e.id === row.choice);
    if (!envelope) return null;
    const after = envelopeAfter(envelope.balance, row.value, laid.way === "in");
    return (
      <span
        className={after.short ? styles.short : styles.sub}
      >{`${money(after.amount)} ${after.short ? "short" : "left"}`}</span>
    );
  };

  /** What the open row says: where the entry waits to be told, or what nobody has taken yet. */
  const openText = (part: Part, several: boolean) => {
    if (part === "envelopes" && laid.way === "in") return "Unallocated";
    const what = part === "envelopes" ? "envelope" : isFiling(part) ? "category" : "account";
    if (several && isFiling(part)) return `No ${what}`;
    return isFiling(part) ? "Optional" : "Account";
  };

  const mark = (part: Part, row: PartRow) => {
    if (part === "envelopes") {
      if (row.choice === null && laid.way !== "in") return null;
      return (
        <span className={styles.mark}>
          <Icon name="mail" />
        </span>
      );
    }
    if (row.choice === null) return null;
    const option = chosen(row.choice, groups);
    if (isFiling(part)) return <CategoryIconTile name={option?.icon ?? "tag"} tint={option?.tint} />;
    return (
      <span className={option?.budget ? `${styles.mark} ${styles.budget}` : styles.mark}>
        {withContact([row.choice], groups) ? <Icon name="user" /> : <CategoryIcon name={option?.icon ?? "landmark"} />}
      </span>
    );
  };

  /** An empty side's usual accounts, a tap each, and the whole list after them. */
  const suggested = (side: Side, key: string, options: PickGroup["options"]) => (
    <div key={key} className={`${styles.row} ${styles.suggested}`}>
      <div className={styles.usual} role="group" aria-label={`Usual accounts, ${titleOf(side)}`}>
        {options.map((option) => (
          <button
            key={option.id}
            type="button"
            className={styles.suggestion}
            onClick={() => {
              choose(side, key, option.id);
            }}
          >
            <span className={option.budget ? `${styles.mark} ${styles.budget}` : styles.mark}>
              <CategoryIcon name={option.icon ?? "landmark"} />
            </span>
            {option.label}
          </button>
        ))}
      </div>
      <button
        type="button"
        className={styles.suggestion}
        aria-label={`${titleOf(side)}: All accounts`}
        aria-haspopup="dialog"
        onClick={() => {
          setPicking({ part: side, key });
        }}
      >
        All
      </button>
    </div>
  );

  const group = (part: Part) => {
    const rows = laid[part];
    const used = [...state.credit, ...state.debit].map((r) => r.choice);
    const usuals = part === "envelopes" ? [] : usualOn(state.kind, part, usual, used, groups);
    const whole = laid.whole[part];
    const rest = restIndex(rows);
    const title = titleOf(part);
    const over = allocation(
      whole,
      rows.map((r) => r.value),
      places,
    );
    return (
      <section key={part} className={styles.group} aria-labelledby={`${base}-${part}`}>
        <h2 id={`${base}-${part}`} className={styles.label}>
          {title}
        </h2>
        <div className={rows.length > 1 ? `${styles.rows} ${styles.several}` : styles.rows}>
          {rows.map((row, index) => {
            if (part !== "envelopes" && rows.length === 1 && row.choice === null && usuals.length > 0)
              return suggested(part, row.key, usuals);
            const name = nameOf(part, row.choice);
            const valueId = `${base}-${part}-${row.key}`;
            const active = typing?.part === part && typing.key === row.key;
            // One row is the whole amount and says nothing of it; what it says is what differs from it.
            const says = rows.length > 1 || (row.choice !== null && differs(row.value, state.total));
            const open = row.choice === null;
            const text = name ?? openText(part, rows.length > 1);
            const sub = part === "envelopes" ? holds(row) : null;
            return (
              <div
                key={row.key}
                className={styles.row}
                data-open={open && !(part === "envelopes" && laid.way === "in") ? "" : undefined}
              >
                <button
                  type="button"
                  className={styles.pick}
                  aria-labelledby={`${base}-${part} ${valueId}`}
                  aria-haspopup="dialog"
                  onClick={() => {
                    setPicking({ part, key: row.key });
                  }}
                >
                  {mark(part, row)}
                  <span id={valueId} className={styles.text}>
                    <span className={styles.name}>{text}</span> {says && sub}
                    {row.postedOn !== null && row.postedOn !== state.date && (
                      <span className={styles.sub}>Posts {shortDate(row.postedOn, today)}</span>
                    )}
                  </span>
                  {!says && sub}
                </button>
                {!says ? null : row.choice === null || rows.length === 1 ? (
                  <span className={styles.rowAmount}>
                    <span className={styles.figure}>{money(row.value)}</span>
                  </span>
                ) : (
                  <RowAmount
                    label={text}
                    value={row.value}
                    symbol={symbol === "₹" ? symbol : ""}
                    rest={index === rest}
                    active={active}
                    grouping={grouping}
                    onActive={() => {
                      onTyping({ part, key: row.key });
                    }}
                    onChange={(amount) => {
                      setRows(part, (now) => withAmount(now, row.key, amount));
                    }}
                  />
                )}
              </div>
            );
          })}
          {part === laid.scaled[0] && laid.typesFor[part] && (
            <p className={styles.scaled} aria-live="polite">{`Scaled to your ${money(whole)} share`}</p>
          )}
          {positive(whole) && over.over && (
            <p className={styles.over} aria-live="polite">
              {`${formatMoney(over.left.replace("-", ""), grouping)}${code ? ` ${code}` : ""} over`}
            </p>
          )}
        </div>
      </section>
    );
  };

  // A share of a bill that is nothing (the others owe all of it) has nothing to file.
  const parts: Part[] = screenOrder(state.kind).filter(
    (side) => !(isCategorySide(state.kind, side) && positive(state.total) && isNothing(laid.whole[side])),
  );
  if (laid.way !== null) parts.push("envelopes");
  const count = parts.reduce((n, part) => n + laid[part].length, 0);
  const envelopeGroups: PickGroup[] = [
    {
      title: "Envelopes",
      options: envelopes.map((e) => ({ id: e.id, label: e.label, budget: true, balance: e.balance })),
    },
  ];

  const picked = picking ? state[picking.part] : [];
  /* v8 ignore next -- @preserve: a row that is kept has a choice; only the drawn open one has none */
  const pickedIds = picked.flatMap((r) => (r.choice === null ? [] : [r.choice]));
  const pickedRow = picking ? picked.find((r) => r.key === picking.key) : undefined;

  const dense = count > 5;
  const card = dense ? `${styles.card} ${styles.dense}` : styles.card;

  return (
    <>
      <div className={dense ? `${styles.said} ${styles.close}` : styles.said}>
        <div
          role="presentation"
          className={styles.total}
          style={{ fontSize: sizeOf(state.total, dense) }}
          onFocus={() => {
            onTyping(null);
          }}
        >
          {symbol === "₹" && <span className={styles.symbol}>₹</span>}
          <AmountField
            id="total"
            label="Amount"
            big
            short
            groupAsTyped
            // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the first thing a new entry says (the screen decides)
            autoFocus={autoFocus}
            value={state.total}
            onChange={(total) => {
              update((now) => ({ ...now, total }));
            }}
            places={places}
            grouping={grouping}
          />
          {symbol !== "₹" && <span className={styles.code}>{symbol}</span>}
        </div>

        {afterTotal}
      </div>

      {!hideSides && (
        <div className={card} data-testid="entry-card">
          {parts.slice(0, 1).map(group)}
          {shared}
          {parts
            .slice(1)
            .filter((part) => !(budget && part === "envelopes"))
            .map(group)}
        </div>
      )}
      {!hideSides && budget && (
        <div className={card} data-testid="budget-card">
          {budget}
          {parts.includes("envelopes") && group("envelopes")}
        </div>
      )}

      {below}

      {/* The sheets sit outside the screen's form: a sheet's own form must not submit the screen's (React carries a
          submit up through a portal, so it is stopped here too). */}
      {createPortal(
        <div
          onSubmit={(event) => {
            event.stopPropagation();
          }}
        >
          {picking && (
            <Picker
              open
              title={titleOf(picking.part)}
              groups={picking.part === "envelopes" ? envelopeGroups : offered(state.kind, picking.part, groups)}
              value={pickedRow?.choice ?? null}
              otherSide={picking.part === "envelopes" ? null : (state[other(picking.part)][0]?.choice ?? null)}
              taken={pickedIds.filter((id) => id !== pickedRow?.choice)}
              searchLabel="Search or add new"
              {...(picking.part === "envelopes"
                ? {
                    figure: (option: PickGroup["options"][number]) => {
                      /* v8 ignore next -- @preserve: an envelope always says what it holds */
                      const now = envelopeAfter(option.balance ?? "0", "0", false);
                      return (
                        <span className={now.short ? `${pick.balance} ${pick.short}` : pick.balance}>
                          {`${money(now.amount)} ${now.short ? "short" : "left"}`}
                        </span>
                      );
                    },
                  }
                : {})}
              onNew={{
                noun: quickKind(state.kind, picking.part).what,
                open: (name) => {
                  setMaking({ ...picking, name, kind: quickKind(state.kind, picking.part) });
                },
              }}
              onMany={(ids) => {
                const { part } = picking;
                const next = withTicked(asDrawn(state, part, laid), ids);
                setRows(part, () => next);
                // Several: the first that waits for its amount is typed next; the last takes the rest.
                const first = next.length > 1 ? next.find((r) => !r.touched) : undefined;
                if (first) onTyping({ part, key: first.key });
              }}
              // A side that has several opens with them ticked: that is how one is added or taken off.
              startTicked={picked.length > 1 && picking.key !== OPEN ? pickedIds : undefined}
              onChange={(id) => {
                choose(picking.part, picking.key, id);
              }}
              onClose={() => {
                setPicking(null);
              }}
            />
          )}
          {making && (
            <QuickAdd
              making={making.kind}
              startName={making.name}
              accountTypes={accountTypes}
              onMade={(id) => {
                choose(making.part, making.key, id);
              }}
              onClose={() => {
                setMaking(null);
              }}
            />
          )}
        </div>,
        document.body,
      )}
    </>
  );
}
