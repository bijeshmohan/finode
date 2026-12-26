// The Envelopes page (classic envelopes; "Just the envelopes", the owner's choice, 2026-12-23): no hero. One card at the
// top holds only what needs the person (money in no envelope with Fill, short envelopes with Cover, entries to sort) and
// is not there when nothing does; then every other envelope, its name, a bar of what is left of the last fill and what
// is in it; then Credit Dues (finode's own) while it holds anything. A row opens the envelope's own page.
import { useState } from "react";
import { Link } from "react-router";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import { InBar } from "../../components/TopBar";
import { formatMoney, withCurrency } from "../../lib/money";
import { positive } from "../../lib/split";
import styles from "./Envelopes.module.css";
import { FillSheet } from "./FillSheet";
import { MoveSheet, type Pot } from "./MoveSheet";
import { rowFigure } from "./credit";
import { type EnvelopesView, useEnvelopes } from "../../api/envelopes";
import type { EnvelopeRow } from "./queries";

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

/** What opens an envelope's page: its name, the bar of what is left of its last fill, and what is in it. */
function EnvelopeLink({ row }: { row: EnvelopeRow }) {
  return (
    <Link className={styles.open} to={`/envelopes/${row.envelope_id}`}>
      <span className={styles.main}>
        <span className={styles.name}>{row.name}</span>
        {!row.short && row.percent !== null && row.percent !== undefined && (
          <span className={`${styles.bar} ${styles.level}`} aria-hidden="true">
            <i style={{ width: `${String(Math.max(row.percent, 2))}%` }} />
          </span>
        )}
      </span>
      <Money value={rowFigure(row)} plain={!row.short} />
    </Link>
  );
}

function EnvelopeRows({ rows }: { rows: EnvelopeRow[] }) {
  return (
    <div className={styles.list} data-list-card="">
      {rows.map((row) => (
        <div key={row.envelope_id} className={styles.row}>
          <EnvelopeLink row={row} />
        </div>
      ))}
    </div>
  );
}

/** Names for a first envelope (the owner's choice, 2026-12-25): a tap fills in the name on the form, nothing more. */
const IDEAS = ["Groceries", "Rent", "Eating out", "Travel"] as const;

const isZero = (value: string) => !/[1-9]/.test(value);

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

/** What a move sheet opens with. */
interface Moving {
  title: string;
  from: string | null;
  to: string | null;
  amount: string;
}

/** What needs the person, a line each with its one action; nothing at all when nothing does. */
function NeedsYou({
  view,
  short,
  onFill,
  onMove,
}: {
  view: EnvelopesView;
  short: EnvelopeRow[];
  onFill: () => void;
  onMove: (moving: Moving) => void;
}) {
  const grouping = useGrouping();
  const over = view.unallocated.startsWith("-");
  const unallocated = !isZero(view.unallocated);
  // The rows come fullest first.
  const fullest = view.rows.find((r) => positive(r.balance));
  const canFill = view.has_budget_accounts && view.rows.length + view.short.length > 0;
  if (!unallocated && short.length === 0 && view.to_sort === 0) return null;
  return (
    <div className={styles.list} data-list-card="" data-testid="needs-you">
      {unallocated && (
        <div className={styles.row}>
          <span className={styles.main}>
            <span className={styles.name}>Unallocated</span>
          </span>
          <span data-testid="unallocated-figure">
            <Money value={view.unallocated} />
          </span>
          {over && fullest && (
            <button
              type="button"
              className={`${styles.pill} ${styles.lead}`}
              onClick={() => {
                onMove({
                  title: "Take back",
                  from: fullest.envelope_id,
                  to: null,
                  amount: formatMoney(view.unallocated.slice(1), grouping),
                });
              }}
            >
              Take back
            </button>
          )}
          {!over && canFill && (
            <button
              type="button"
              className={`${styles.pill} ${styles.lead}`}
              aria-label="Fill envelopes"
              onClick={onFill}
            >
              Fill
            </button>
          )}
        </div>
      )}
      {short.map((row) => (
        <div key={row.envelope_id} className={styles.row}>
          <EnvelopeLink row={row} />
          <button
            type="button"
            className={styles.pill}
            aria-label={`Cover ${row.name}`}
            onClick={() => {
              onMove({
                title: `Cover ${row.name}`,
                // With nothing in Unallocated the money has to come out of an envelope: the fullest, to begin with.
                from: positive(view.unallocated) ? null : (fullest?.envelope_id ?? null),
                to: row.envelope_id,
                amount: formatMoney(row.to_cover, grouping),
              });
            }}
          >
            Cover
          </button>
        </div>
      ))}
      {view.to_sort > 0 && (
        <Link className={styles.row} to="/envelopes/to-sort">
          <span className={styles.main}>
            <span className={styles.name}>
              {view.to_sort} {view.to_sort === 1 ? "entry" : "entries"} to sort
            </span>
          </span>
          {positive(view.to_file_total) && <Money value={view.to_file_total} />}
          <span className={styles.pill} aria-hidden="true">
            Sort
          </span>
        </Link>
      )}
    </div>
  );
}

function Page({ view }: { view: EnvelopesView }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const [filling, setFilling] = useState(false);
  const [moving, setMoving] = useState<Moving | null>(null);
  // Credit Dues goes short when money was moved out of it: it is listed, and covered, with the other short ones.
  const creditShort = view.credit?.short ? view.credit : null;
  const short = creditShort ? [creditShort, ...view.short] : view.short;
  const credit = view.credit && !creditShort && !isZero(view.credit.balance) ? view.credit : null;
  return (
    <>
      <NeedsYou
        view={view}
        short={short}
        onFill={() => {
          setFilling(true);
        }}
        onMove={setMoving}
      />
      {!view.has_budget_accounts && (
        <EmptyState
          icon="mail"
          title="Add your first account"
          action={<EmptyAction to="/accounts/new">Add account</EmptyAction>}
        >
          Envelopes share out the money in your accounts. Start with your bank account or the cash you have.
        </EmptyState>
      )}
      {view.show_intro && view.rows.length > 0 && (
        <p className={look.muted}>Put money in an envelope for each thing you spend on. Spending comes out of it.</p>
      )}
      {view.rows.length > 0 && (
        <>
          <h2 className={styles.section}>
            <span>In envelopes</span> <span>{withCurrency(formatMoney(view.in_envelopes, grouping), code)}</span>
          </h2>
          <EnvelopeRows rows={view.rows} />
        </>
      )}
      {credit && (
        <div className={styles.own}>
          <EnvelopeRows rows={[credit]} />
        </div>
      )}
      {view.rows.length > 0 ? (
        /* One add line after the list, as on Accounts and Categories (the owner's choice, 2026-12-01). */
        <Link className={look.addRow} to="/envelopes/new">
          <Icon name="plus" />
          Add envelope
        </Link>
      ) : (
        view.short.length === 0 &&
        view.has_budget_accounts && (
          <EmptyState
            icon="mail"
            title="Make your first envelope"
            ideas={
              <div className={styles.ideas}>
                {IDEAS.map((name) => (
                  <Link key={name} to={`/envelopes/new?name=${encodeURIComponent(name)}`}>
                    <Icon name="plus" />
                    {name}
                  </Link>
                ))}
              </div>
            }
            action={<EmptyAction to="/envelopes/new">New envelope</EmptyAction>}
          >
            An envelope holds money for one thing. What you spend on it comes out of it.
          </EmptyState>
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
        open={moving !== null}
        onClose={() => {
          setMoving(null);
        }}
        title={moving?.title ?? ""}
        pots={potsOf(view)}
        from={moving?.from ?? null}
        to={moving?.to ?? null}
        amount={moving?.amount ?? ""}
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
