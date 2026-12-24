// The Add screen's card (the owner's choice, 2026-12-24, layout A): the amount, then one card laid out like an entry's
// own page: the accounts, what it was for (Category) and which envelopes paid (Envelope), a row each, chosen in our own
// picker, with "＋ New" to make one on the way. Categories and envelopes are optional: what is left out waits in To sort.
// All the arithmetic is worked out from what was typed (layout.ts); the server decides what the choices record.
import { type ReactNode, useId, useState } from "react";
import { createPortal } from "react-dom";

import { useCurrency, useGrouping, usePlaces, useSignedMoney, useSymbol } from "../../app/currency";
import { useToday } from "../../app/session";
import { shortDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { allocation, differs, envelopeAfter, positive } from "../../lib/split";
import { AmountField } from "../AmountField";
import { CategoryIcon, CategoryIconTile } from "../CategoryIcon";
import { Icon } from "../Icon";
import {
  canSwap,
  chosen,
  isCategorySide,
  KINDS,
  type Kind,
  keepsChoice,
  offered,
  screenOrder,
  type Side,
} from "./kinds";
import type { EnvelopeOption, Layout, LinesState, Part, PartRow } from "./layout";
import styles from "./Lines.module.css";
import { Picker } from "./Picker";
import pick from "./Picker.module.css";
import { QuickAdd, type QuickKind } from "./QuickAdd";
import type { AccountTypeOption, PickGroup } from "./queries";
import { RowAmount } from "./RowAmount";
import { OPEN, restIndex, type RowState, withAmount, withChoice, withTicked } from "./rows";

type Update<S> = (next: (now: S) => S) => void;

/** The row the keypad types into; none: the amount. */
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

/** The state with another kind: what the new kind does not offer is unchosen, its envelopes with it. Tapping the kind
 * it has offers every account ("other"). */
export function withKindChosen<S extends LinesState>(now: S, tapped: Kind, groups: PickGroup[]): S {
  const kind: Kind = tapped === now.kind ? "other" : tapped;
  const keep = (side: Side): RowState[] => now[side].filter((r) => keepsChoice(kind, side, r.choice, groups));
  return { ...now, kind, credit: keep("credit"), debit: keep("debit"), envelopes: [] };
}

interface LinesProps<S extends LinesState> {
  state: S;
  update: Update<S>;
  /** The state worked out: rows, amounts, what the envelopes can cover. */
  laid: Layout;
  groups: PickGroup[];
  envelopes: EnvelopeOption[];
  accountTypes: AccountTypeOption[];
  typing: Typing;
  onTyping: (row: Typing) => void;
  /** Whether the amount takes the focus at once. */
  autoFocus?: boolean;
  /** The card is not drawn (an income's Split says both sides itself). */
  hideSides?: boolean;
  /** The screen brings its own keypad for the amounts. */
  keypad?: boolean;
  /** Drawn right under the amount (the payee). */
  afterTotal?: ReactNode;
  /** Drawn after the card (the chips and what they open). */
  below?: ReactNode;
}

export function Lines<S extends LinesState>({
  state,
  update,
  laid,
  groups,
  envelopes,
  accountTypes,
  typing,
  onTyping,
  autoFocus = false,
  hideSides = false,
  keypad = false,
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
    update((now) => ({ ...now, [part]: next(now[part]) }));
  };
  const choose = (part: Part, key: string, id: string | null) => {
    if (id !== null) setRows(part, (rows) => withChoice(rows, key, id));
  };

  const swap = () => {
    update((now) => ({
      ...now,
      credit: now.debit,
      debit: now.credit,
      envelopes: [], // the money crosses the other way now
      // An expense turned round is no longer an expense (a refund, say): every account is offered again.
      kind: now.kind === "transfer" ? "transfer" : "other",
    }));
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
    if (several) return isFiling(part) ? "None yet" : "Choose";
    return isFiling(part) ? "Optional" : "Choose";
  };

  const mark = (part: Part, row: PartRow) => {
    const settled = part === "envelopes" && row.choice === null && laid.way === "in";
    if (row.choice === null && !settled) {
      return (
        <span className={`${styles.mark} ${styles.dashed}`}>
          {part === "envelopes" ? <Icon name="mail" /> : <Icon name={isFiling(part) ? "tag" : "plus"} />}
        </span>
      );
    }
    if (part === "envelopes") {
      return (
        <span className={styles.mark}>
          <Icon name="mail" />
        </span>
      );
    }
    const option = chosen(row.choice, groups);
    if (isFiling(part)) return <CategoryIconTile name={option?.icon ?? "tag"} tint={option?.tint} />;
    return (
      <span className={styles.mark}>
        <CategoryIcon name={option?.icon ?? "landmark"} size={16} />
      </span>
    );
  };

  const group = (part: Part) => {
    const rows = laid[part];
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
        <div className={styles.rows}>
          {rows.map((row, index) => {
            const name = nameOf(part, row.choice);
            const valueId = `${base}-${part}-${row.key}`;
            const active = typing?.part === part && typing.key === row.key;
            // One row is the whole amount and says nothing of it; what it says is what differs from it.
            const says = rows.length > 1 || (row.choice !== null && differs(row.value, state.total));
            return (
              <div key={row.key} className={styles.row} data-open={row.choice === null ? "" : undefined}>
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
                    <span className={styles.name}>{name ?? openText(part, rows.length > 1)}</span>{" "}
                    {part === "envelopes" && holds(row)}
                    {row.postedOn !== null && row.postedOn !== state.date && (
                      <span className={styles.sub}>Posts {shortDate(row.postedOn, today)}</span>
                    )}
                  </span>
                </button>
                {!says ? (
                  <span className={styles.chevron} aria-hidden="true">
                    <Icon name="chevron-right" />
                  </span>
                ) : row.choice === null || rows.length === 1 ? (
                  <span className={styles.rowAmount}>
                    <span className={styles.figure}>{money(row.value)}</span>
                  </span>
                ) : (
                  <RowAmount
                    label={name ?? title}
                    value={row.value}
                    symbol={symbol === "₹" ? symbol : ""}
                    rest={index === rest}
                    quiet={part === "envelopes"}
                    active={active}
                    keypad={keypad}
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
          {positive(whole) && over.over && (
            <p className={styles.over} aria-live="polite">
              {`${formatMoney(over.left.replace("-", ""), grouping)}${code ? ` ${code}` : ""} over`}
            </p>
          )}
          {part === "credit" && canSwap(state.kind) && (
            <button
              type="button"
              className={styles.swap}
              aria-label="Swap From and To"
              title="Swap From and To"
              onClick={swap}
            >
              <Icon name="swap" />
            </button>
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
  const pickedIds = picked.flatMap((r) => (r.choice === null ? [] : [r.choice]));
  const pickedRow = picking ? picked.find((r) => r.key === picking.key) : undefined;

  return (
    <>
      <div
        role="presentation"
        className={count > 4 ? `${styles.total} ${styles.close}` : styles.total}
        onFocus={() => {
          onTyping(null);
        }}
      >
        {symbol === "₹" && <span className={styles.symbol}>₹</span>}
        <AmountField
          id="total"
          label="Amount"
          big
          groupAsTyped
          // eslint-disable-next-line jsx-a11y-x/no-autofocus -- only on a computer, where it raises no keypad (the screen decides)
          autoFocus={autoFocus}
          value={state.total}
          onChange={(total) => {
            update((now) => ({ ...now, total }));
          }}
          places={places}
          grouping={grouping}
          keypad={keypad}
        />
        {symbol !== "₹" && <span className={styles.code}>{symbol}</span>}
      </div>

      {afterTotal}

      {!hideSides && (
        <div className={count > 4 ? `${styles.card} ${styles.dense}` : styles.card} data-testid="entry-card">
          {parts.map(group)}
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
                const next = withTicked(state[part], ids);
                setRows(part, () => next);
                // Several: the keypad goes to the first that waits for its amount; the last takes the rest.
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
