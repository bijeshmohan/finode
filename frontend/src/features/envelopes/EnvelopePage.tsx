// One envelope's page, one month at a time (the owner's choice, 2026-12-25): its name, the month on the line under it,
// what was in it at the month's end (today for this month), what the month started with, its fills, spending and moves
// out, Fill and Move (this month only: they move money now), and that month's register by day, each line with what was
// left in the envelope after it. The money carries over: a month only chooses what is looked at. Credit Dues has Fill and Move
// too (2026-12-23), but no menu: it is never renamed, merged or deleted.
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { Figure } from "../../components/Figure";
import form from "../../components/Forms.module.css";
import { BackLink } from "../../components/BackLink";
import { EmptyMonth } from "../../components/EmptyPeriod";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { monthBars, PeriodBars } from "../../components/PeriodBars";
import { PeriodLine } from "../../components/PeriodLine";
import { SignedAmount } from "../../components/SignedAmount";
import { Skeleton } from "../../components/Skeleton";
import { Menu } from "../../components/Menu";
import { InBar, InBarActions } from "../../components/TopBar";
import { friendlyDate, monthLabel } from "../../lib/dates";
import { balanceSign, formatMoney, signedMoney, withCurrency } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { Money } from "./EnvelopesPage";
import styles from "./Envelopes.module.css";
import { TransactionSheet } from "../../components/entries/TransactionSheet";
import { useOpenEntry } from "../../components/entries/useOpenEntry";
import { creditLine } from "./credit";
import { MergeSheet } from "./MergeSheet";
import { MoveSheet, type Pot } from "./MoveSheet";
import { type EnvelopeLine, type EnvelopeView, useEnvelope } from "./queries";

/** What a line did to the envelope: green with a + when money went in, plain when it left, as in an account's list. */
function Moved({ value }: { value: string }) {
  const out = value.startsWith("-");
  return (
    <span className={out ? styles.figure : `${styles.figure} ${styles.into}`}>
      <SignedAmount value={value} sign={out ? "" : "+"} />
    </span>
  );
}

function title(line: EnvelopeLine): string {
  const other = line.other_name ?? "Unallocated";
  switch (line.kind) {
    case "fill":
      return "Filled from Unallocated";
    case "take_back":
      return "Back to Unallocated";
    case "move_in":
      return `Moved from ${other}`;
    case "move_out":
      return `Moved to ${other}`;
    case "refund":
      return line.payee ?? line.note ?? "Refund";
    case "reserved":
      return line.payee ?? line.note ?? "Spent on credit";
    case "repaid":
      return line.payee ?? line.note ?? "Repaid";
    default:
      return line.payee ?? line.note ?? "Spent";
  }
}

function Body({ view, onMonth }: { view: EnvelopeView; onMonth: (month: string | null) => void }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const [moving, setMoving] = useState<"fill" | "move" | null>(null);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  const me = view.envelope;
  const pots: Pot[] = [
    { id: null, name: "Unallocated", balance: "" },
    { id: me.envelope_id, name: me.name, balance: me.balance },
    ...[...view.others, ...(view.credit ? [view.credit] : [])].map((o) => ({
      id: o.envelope_id,
      name: o.name,
      balance: o.balance,
    })),
  ];
  const days: { day: string; lines: EnvelopeLine[] }[] = [];
  for (const line of view.lines) {
    const last = days.at(-1);
    if (last?.day === line.date) last.lines.push(line);
    else days.push({ day: line.date, lines: [line] });
  }
  const { month } = view;
  const thisMonth = today.slice(0, 7);
  const facts: [string, string][] = [
    [view.system ? "Kept" : "Filled", month.filled],
    [view.system ? "Repaid" : "Spent", month.spent],
    ...(sameAmount(month.moved_out, "0") ? [] : [["Moved out", month.moved_out] as [string, string]]),
  ];
  // Nothing ever went in or out: no month to choose and no ₹0 card, only the first step (2026-12-27).
  const unused = days.length === 0 && view.nearest == null && sameAmount(me.balance, "0");
  const pick = (chosen: string) => {
    onMonth(chosen === thisMonth ? null : chosen);
  };
  return (
    <>
      <div className={look.nameRow}>
        <h1>{me.name}</h1>
      </div>
      {!unused && (
        <PeriodLine
          period={monthLabel(month.month, thisMonth)}
          count={view.lines.length}
          noun="entry"
          plural="entries"
        />
      )}
      {!unused && (
        <section className={`${look.heroCard} ${styles.month}`} aria-label="Balance">
          <div className={look.heroTop}>
            <span>{view.system && month.current ? creditLine(me, money) : "In this envelope"}</span>
          </div>
          <p
            className={`${look.heroBalance} ${month.closing.startsWith("-") ? styles.below : ""}`.trim()}
            data-testid="envelope-figure"
          >
            <Figure value={month.closing} />
          </p>
          <p className={styles.started}>
            {month.current ? "Today" : "At the month's end"} · started at{" "}
            {signedMoney(month.opening, grouping, code, balanceSign(month.opening))}
          </p>
          <dl className={styles.facts}>
            {facts.map(([label, amount]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{money(amount)}</dd>
              </div>
            ))}
          </dl>
          {view.system && me.short && month.current && (
            <span className={look.heroNote}>
              <Money value={`-${me.to_cover}`} /> to cover
            </span>
          )}
          {!view.closed && month.current && (
            <div className={styles.actions}>
              <button
                type="button"
                className={form.primary}
                onClick={() => {
                  setMoving("fill");
                }}
              >
                <Icon name="plus" /> {view.system && me.short ? "Cover" : "Fill"}
              </button>
              <button
                type="button"
                className={look.secondary}
                onClick={() => {
                  setMoving("move");
                }}
              >
                Move
              </button>
            </div>
          )}
          <PeriodBars bars={monthBars(view.months)} selected={month.month} onPick={pick} inCard />
        </section>
      )}
      {days.length === 0 && view.nearest != null && (
        <EmptyMonth
          month={month.month}
          nearest={view.nearest}
          noun="entry"
          address={(m) => (m === thisMonth ? "?" : `?month=${m}`)}
          under
        />
      )}
      {!unused && days.length === 0 && view.nearest == null && (
        <p className={look.muted}>Nothing in {monthLabel(month.month, thisMonth)}.</p>
      )}
      {unused &&
        (view.system ? (
          <EmptyState icon="mail" title="Nothing owed on credit">
            When you spend on a credit card, the money for its bill is kept here until you pay it.
          </EmptyState>
        ) : (
          <EmptyState
            icon="mail"
            title="This envelope is empty"
            action={
              !view.closed && (
                <EmptyAction
                  onClick={() => {
                    setMoving("fill");
                  }}
                >
                  Fill envelope
                </EmptyAction>
              )
            }
          >
            {view.closed
              ? "It was closed before anything went in or out."
              : `Fill it to set money aside for ${me.name}. What you spend from it shows here.`}
          </EmptyState>
        ))}
      {days.map(({ day, lines }) => (
        <section key={day}>
          <h2 className={styles.section}>{friendlyDate(day, today)}</h2>
          <div className={styles.list}>
            {lines.map((line, n) => {
              const inner = (
                <>
                  <span className={styles.main}>
                    <span className={styles.name}>{title(line)}</span>
                    <span className={styles.sub}>{money(line.balance)} left</span>
                  </span>
                  <Moved value={line.amount} />
                </>
              );
              const entry = line.transaction_id;
              return entry ? (
                // An entry opens in its sheet over this page, as on a category's page (there is no
                // /transactions/:id page: that address showed "Page not found").
                <button
                  key={`${entry}-${String(n)}`}
                  type="button"
                  className={`${styles.row} ${styles.rowButton}`}
                  onClick={() => {
                    openEntry(entry);
                  }}
                >
                  {inner}
                </button>
              ) : (
                <div key={`${line.move_id ?? ""}-${String(n)}`} className={styles.row}>
                  {inner}
                </div>
              );
            })}
          </div>
        </section>
      ))}
      {openId && <TransactionSheet key={openId} id={openId} onClose={closeEntry} onOpen={openEntry} />}
      <MoveSheet
        open={moving !== null}
        onClose={() => {
          setMoving(null);
        }}
        title={moving === "fill" ? `${view.system && me.short ? "Cover" : "Fill"} ${me.name}` : `Move from ${me.name}`}
        pots={pots}
        from={moving === "fill" ? null : me.envelope_id}
        to={moving === "fill" ? me.envelope_id : (view.others[0]?.envelope_id ?? null)}
        amount={moving === "fill" && me.short ? formatMoney(me.to_cover, grouping) : ""}
      />
    </>
  );
}

/** The envelope's menu: edit it (name, note; deleting is on that form), or merge it into another. */
function EnvelopeMenu({ view }: { view: EnvelopeView }) {
  const [open, setOpen] = useState(false);
  const [merging, setMerging] = useState(false);
  const envelopeId = view.envelope.envelope_id;
  const back = encodeURIComponent(`/envelopes/${envelopeId}`);
  return (
    <>
      <Menu open={open} onToggle={setOpen}>
        <Link to={`/envelopes/${envelopeId}/edit?back=${back}`}>
          <Icon name="edit" />
          Edit envelope
        </Link>
        {view.others.length > 0 && (
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              setMerging(true);
            }}
          >
            <Icon name="swap" />
            Merge into…
          </button>
        )}
      </Menu>
      <MergeSheet
        open={merging}
        onClose={() => {
          setMerging(false);
        }}
        envelope={view.envelope}
        others={view.others}
      />
    </>
  );
}

export function EnvelopePage() {
  const { envelopeId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const query = useEnvelope(envelopeId, params.get("month") ?? "");
  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/envelopes">
          <Icon name="back" />
          Envelopes
        </BackLink>
      </InBar>
      {query.data && !query.data.system && (
        <InBarActions>
          <EnvelopeMenu key={envelopeId} view={query.data} />
        </InBarActions>
      )}
      {query.isError && (
        <LoadError
          error={query.error}
          onRetry={() => void query.refetch()}
          gone={{ what: "envelope", to: "/envelopes", list: "Envelopes" }}
        />
      )}
      {!query.data && !query.isError && <Skeleton />}
      {query.data && (
        <Body
          key={envelopeId}
          view={query.data}
          onMonth={(month) => {
            setParams(month ? { month } : {});
          }}
        />
      )}
    </>
  );
}
