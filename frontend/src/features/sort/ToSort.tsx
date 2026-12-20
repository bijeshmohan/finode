// To sort (2026-12-20): the entries that still need an envelope (money that left the budget and is in none) or a
// category (an expense or income on the root). The Envelopes page shows one card while any wait; the list says what each
// entry still needs, and a row opens the entry's details, where both parts are split.
import { Link } from "react-router";

import { useSignedMoney } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import rows from "../../components/Rows.module.css";
import { Skeleton } from "../../components/Skeleton";
import { InBar } from "../../components/TopBar";
import { positive } from "../../lib/split";
import { Icon } from "../../components/Icon";
import { TransactionSheet } from "../transactions/TransactionSheet";
import { useOpenEntry } from "../transactions/useOpenEntry";
import { useToSort } from "./queries";
import styles from "./Sort.module.css";

export function ToSortCard({ count, total }: { count: number; total: string }) {
  const cash = useSignedMoney();
  if (count === 0) return null;
  return (
    <Link className={styles.card} to="/envelopes/to-sort">
      <CategoryIconTile name="circle-dashed" tint="amber" />
      <span className={styles.cardText}>
        <b>
          {count} {count === 1 ? "entry" : "entries"} to sort
        </b>
        <span>{positive(total) ? `${cash(total, "")} in no envelope` : "Waiting for a category"}</span>
      </span>
    </Link>
  );
}

export function ToSortPage() {
  const cash = useSignedMoney();
  const query = useToSort();
  const [openId, open, close] = useOpenEntry();
  const view = query.data;
  return (
    <>
      <InBar>
        <Link className={look.back} to="/envelopes">
          <Icon name="back" />
          Envelopes
        </Link>
      </InBar>
      <h1 className={look.title}>To sort</h1>
      <p className={look.muted}>
        What each entry still needs: the part in no envelope, the part with no category. Open one to split it.
      </p>
      {query.isError && <LoadError error={query.error} onRetry={() => void query.refetch()} />}
      {!view && !query.isError && <Skeleton hero={false} />}
      {view &&
        (view.entries.length ? (
          <div className={rows.tile} data-list-card="">
            {view.entries.map((e) => (
              <button
                key={e.row.id}
                type="button"
                className={rows.row}
                onClick={() => {
                  open(e.row.id);
                }}
              >
                <CategoryIconTile name={e.row.icon} tint={e.row.tint} />
                <span className={rows.main}>
                  <span className={rows.name}>{e.row.title}</span>
                  <span className={styles.badges}>
                    {positive(e.envelope_left) && (
                      <span className={styles.badge}>Envelope · {cash(e.envelope_left, "")}</span>
                    )}
                    {positive(e.category_left) && (
                      <span className={styles.badge}>Category · {cash(e.category_left, "")}</span>
                    )}
                  </span>
                </span>
                <span className={rows.amount}>{cash(e.row.amount, "")}</span>
              </button>
            ))}
          </div>
        ) : (
          <div className={look.empty}>
            <p>Everything is sorted.</p>
          </div>
        ))}
      {openId && <TransactionSheet key={openId} id={openId} onClose={close} onOpen={open} />}
    </>
  );
}
