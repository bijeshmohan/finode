// The Envelopes page (classic envelopes, docs/developer/envelopes.md): Unallocated as the hero with Fill envelopes,
// then Credit Dues (finode's own), the short envelopes (below zero until covered, each with Cover; Credit Dues among
// them while it holds less than is owed), then every other envelope with what is in it, its last fill or spend, and a
// bar of what is left of the last fill. A row opens the envelope's own page.
import { type ReactNode, useState } from "react";
import { Link } from "react-router";

import { useCurrency, useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { Figure } from "../../components/Figure";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { Skeleton } from "../../components/Skeleton";
import { InBar } from "../../components/TopBar";
import form from "../../components/Forms.module.css";
import { shortDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { ToSortCard } from "../sort/ToSort";
import styles from "./Envelopes.module.css";
import { FillSheet } from "./FillSheet";
import { MoveSheet, type Pot } from "./MoveSheet";
import { creditLine, rowFigure } from "./credit";
import { type EnvelopeRow, type EnvelopesView, useEnvelopes } from "./queries";

/** "Filled ₹5,000 · 1 Dec" / "Spent ₹412 · today": an envelope's last fill or spend. */
function useLastLine(): (row: EnvelopeRow) => string {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  return (row) => {
    if (!row.last_kind || !row.last_amount || !row.last_date) return "Nothing in it yet";
    const when = row.last_date === today ? "today" : shortDate(row.last_date, today);
    const what = row.last_kind === "fill" ? "Filled" : "Spent";
    return `${what} ${withCurrency(formatMoney(row.last_amount, grouping), code)} · ${when}`;
  };
}

/** An amount with its sign before the currency. Red only for a real negative (a short envelope's balance); money
 * spent from an envelope stays plain ink, as in every list (pass `plain`). */
export function Money({ value, plain = false }: { value: string; plain?: boolean }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const negative = value.startsWith("-");
  const text = withCurrency(formatMoney(negative ? value.slice(1) : value, grouping), code);
  return (
    <span className={negative && !plain ? `${styles.figure} ${styles.negative}` : styles.figure}>
      {negative ? `−${text}` : text}
    </span>
  );
}

function EnvelopeRows({ rows, children }: { rows: EnvelopeRow[]; children?: (row: EnvelopeRow) => ReactNode }) {
  const lastLine = useLastLine();
  const grouping = useGrouping();
  const code = useCurrency();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <div className={styles.list} data-list-card="">
      {rows.map((row) => (
        <div key={row.envelope_id} className={styles.row}>
          <Link
            className={styles.row}
            style={{ flex: 1, padding: 0, minWidth: 0 }}
            to={`/envelopes/${row.envelope_id}`}
          >
            <span className={styles.main}>
              <span className={styles.name}>{row.name}</span>
              <span className={styles.sub}>
                {row.owed != null ? creditLine(row, money) : row.short ? "Overspent" : lastLine(row)}
              </span>
              {!row.short && row.percent !== null && row.percent !== undefined && (
                <span className={styles.bar} aria-hidden="true">
                  <i style={{ width: `${String(Math.max(row.percent, 2))}%` }} />
                </span>
              )}
            </span>
            <Money value={rowFigure(row)} />
          </Link>
          {children?.(row)}
        </div>
      ))}
    </div>
  );
}

/** finode's own Credit Dues while it is not short: money kept for what is owed on Credit accounts. Entries fill and
 * empty it by themselves; its page moves money in and out. */
function CreditRow({ row }: { row: EnvelopeRow }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <div className={`${styles.list} ${styles.own}`} data-list-card="">
      <Link className={styles.row} to={`/envelopes/${row.envelope_id}`}>
        <span className={styles.main}>
          <span className={styles.name}>{row.name}</span>
          <span className={styles.sub}>{creditLine(row, money)}</span>
        </span>
        <Money value={row.balance} plain />
      </Link>
    </div>
  );
}

function potsOf(view: Pick<EnvelopesView, "unallocated" | "short" | "rows" | "credit">): Pot[] {
  return [
    { id: null, name: "Unallocated", balance: view.unallocated },
    ...[...view.short, ...view.rows, ...(view.credit ? [view.credit] : [])].map((r) => ({
      id: r.envelope_id,
      name: r.name,
      balance: r.balance,
    })),
  ];
}

function Page({ view }: { view: EnvelopesView }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const [filling, setFilling] = useState(false);
  const [covering, setCovering] = useState<EnvelopeRow | null>(null);
  const over = view.unallocated.startsWith("-");
  // Credit Dues goes short when money was moved out of it: it is listed, and covered, with the other short ones.
  const creditShort = view.credit?.short ? view.credit : null;
  const short = creditShort ? [creditShort, ...view.short] : view.short;
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <>
      <div className={look.hero}>
        <div className={look.heroTop}>
          <span>Unallocated</span>
        </div>
        <span className={look.figure} data-testid="unallocated-figure">
          <Figure value={view.unallocated} />
        </span>
        <span className={look.heroNote}>
          {over
            ? `Over-allocated by ${money(view.unallocated.slice(1))} · take some back from an envelope`
            : "In your accounts and not in any envelope yet."}
        </span>
        {view.has_budget_accounts && (
          <button
            type="button"
            className={form.primary}
            onClick={() => {
              setFilling(true);
            }}
          >
            Fill envelopes
          </button>
        )}
      </div>
      {view.credit && !creditShort && <CreditRow row={view.credit} />}
      <ToSortCard count={view.to_sort} total={view.to_file_total} />
      {!view.has_budget_accounts && (
        <div className={look.empty}>
          <p>No Cash or Credit account yet: envelopes hold the money in them.</p>
          <Link className={look.button} to="/accounts">
            Add an account
          </Link>
        </div>
      )}
      {view.show_intro && view.has_budget_accounts && (
        <p className={look.muted}>Put money in an envelope for each thing you spend on. Spending comes out of it.</p>
      )}
      {short.length > 0 && (
        <>
          <h2 className={styles.section}>Short · {money(view.short_total)} to cover</h2>
          <EnvelopeRows rows={short}>
            {(row) => (
              <button
                type="button"
                className={styles.cover}
                aria-label={`Cover ${row.name}`}
                onClick={() => {
                  setCovering(row);
                }}
              >
                Cover
              </button>
            )}
          </EnvelopeRows>
        </>
      )}
      {view.rows.length > 0 ? (
        <>
          <h2 className={styles.section}>In envelopes · {money(view.in_envelopes)}</h2>
          <EnvelopeRows rows={view.rows} />
          {/* One add line after the list, as on Accounts and Categories (the owner's choice, 2026-12-01). */}
          <Link className={look.addRow} to="/envelopes/new">
            <Icon name="plus" />
            Add envelope
          </Link>
        </>
      ) : (
        short.length === 0 &&
        view.has_budget_accounts && (
          <div className={look.empty}>
            <p>There are no envelopes yet.</p>
            <Link className={look.button} to="/envelopes/new">
              <Icon name="plus" />
              Add an envelope
            </Link>
          </div>
        )
      )}
      <FillSheet
        open={filling}
        onClose={() => {
          setFilling(false);
        }}
        envelopes={[...view.short, ...view.rows]}
        unallocated={view.unallocated}
      />
      <MoveSheet
        open={covering !== null}
        onClose={() => {
          setCovering(null);
        }}
        title={covering ? `Cover ${covering.name}` : ""}
        pots={potsOf(view)}
        from={null}
        to={covering?.envelope_id ?? null}
        amount={covering ? formatMoney(covering.to_cover, grouping) : ""}
      />
    </>
  );
}

export function EnvelopesPage() {
  const query = useEnvelopes();
  return (
    <>
      <InBar>
        <h1>Envelopes</h1>
      </InBar>
      {query.isError && <LoadError error={query.error} onRetry={() => void query.refetch()} />}
      {!query.data && !query.isError && <Skeleton />}
      {query.data && <Page view={query.data} />}
    </>
  );
}
