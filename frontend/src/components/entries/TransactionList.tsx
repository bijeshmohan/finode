// A list of transactions in day sections, newest first. How each row names itself is
// the server's (services/pages/transaction_rows.py); several opening balances on one day fold into one quiet row.
import { useToday } from "../../hooks/session";
import { useCurrency, useGrouping } from "../../hooks/currency";
import { Icon } from "../Icon";
import { Row as ListRow } from "../Row";
import { RowLine } from "../RowLine";
import { SignedAmount } from "../SignedAmount";
import { friendlyDate } from "../../lib/dates";
import { formatMoney, withCurrency, type Sign } from "../../lib/money";
import type { DayTotal, Row } from "./queries";
import { RelatedPill } from "./RelatedPill";
import styles from "./TransactionList.module.css";

interface ListProps {
  rows: Row[];
  /** What each day with more than one entry spent, as the server added it up. */
  days?: DayTotal[];
  onOpen: (id: string) => void;
}

/** Only income has a sign: most entries are spending, so a minus on each says nothing (the owner's choice, 2026-12-29). A move
 * between one's own accounts is grey. */
export const KIND_SIGN: Readonly<Record<Row["kind"], Sign>> = { expense: "", income: "+", transfer: "" };
export const KIND_TONE = { expense: "plain", income: "in", transfer: "quiet" } as const;

function Entry({ row, today, onOpen }: { row: Row; today: string; onOpen: (id: string) => void }) {
  return (
    <li className={row.is_system ? styles.system : undefined}>
      <ListRow
        icon={row.icon}
        tint={row.tint}
        bare
        title={
          <span className={row.related ? styles.titleWithPill : undefined}>
            <span className={styles.titleText}>{row.title}</span>
            {row.related && <RelatedPill related={row.related} today={today} onOpen={onOpen} />}
          </span>
        }
        detail={row.line.length > 0 ? <RowLine line={row.line} /> : undefined}
        figure={<SignedAmount value={row.amount} sign={KIND_SIGN[row.kind]} />}
        figureTone={KIND_TONE[row.kind]}
        onClick={() => {
          onOpen(row.id);
        }}
      />
    </li>
  );
}

export function TransactionList({ rows, days = [], onOpen }: ListProps) {
  const today = useToday();
  const grouping = useGrouping();
  const currency = useCurrency();
  const spent = new Map(days.map((d) => [d.date, d.spent]));
  const byDay = new Map<string, Row[]>();
  for (const row of rows) byDay.set(row.date, [...(byDay.get(row.date) ?? []), row]);
  const ordered = [...byDay.entries()].sort(([a], [b]) => (a < b ? 1 : -1));

  return (
    <div className={styles.list}>
      {ordered.map(([day, items]) => {
        const openings = items.filter((r) => r.is_opening);
        const fold = openings.length > 1;
        const total = spent.get(day);
        return (
          <section key={day}>
            <h3 className={styles.dayHead}>
              <span>{friendlyDate(day, today)}</span>
              {total !== undefined && (
                <span className={styles.dayTotal}>{withCurrency(formatMoney(total, grouping), currency)} spent</span>
              )}
            </h3>
            <ul className={styles.tile} data-list-card="">
              {items
                .filter((r) => !(fold && r.is_opening))
                .map((r) => (
                  <Entry key={r.id} row={r} today={today} onOpen={onOpen} />
                ))}
              {fold && (
                <li className={styles.fold}>
                  <details>
                    <summary>
                      <span className={styles.foldMain}>
                        <span className={styles.foldTitle}>Opening balances</span>
                        <span className={styles.foldSub}>{openings.length} accounts</span>
                      </span>
                      <Icon name="chevron-right" />
                    </summary>
                    <ul>
                      {openings.map((r) => (
                        <Entry key={r.id} row={r} today={today} onOpen={onOpen} />
                      ))}
                    </ul>
                  </details>
                </li>
              )}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
