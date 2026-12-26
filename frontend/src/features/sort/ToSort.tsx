// To sort (2026-12-20): the entries that still need an envelope (money that left the budget and is in none) or a
// category (an expense or income on the root). The Envelopes page shows a line while any wait; the list says what each
// entry still needs, and a row opens the entry's details, where both parts are split.

import { useSignedMoney } from "../../hooks/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import rows from "../../components/Rows.module.css";
import { EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import { InBar } from "../../components/TopBar";
import { positive } from "../../lib/split";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { TransactionSheet } from "../../components/entries/TransactionSheet";
import { useOpenEntry } from "../../components/entries/useOpenEntry";
import { useToSort } from "./queries";
import styles from "./Sort.module.css";

export function ToSortPage() {
  const cash = useSignedMoney();
  const query = useToSort();
  const [openId, open, close] = useOpenEntry();
  const view = query.data;
  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/envelopes">
          <Icon name="back" />
          Envelopes
        </BackLink>
      </InBar>
      <header className={look.head}>
        <h1>To sort</h1>
        {(!view || view.entries.length > 0) && (
          <p className={look.sub}>
            What each entry still needs: the part in no envelope, the part with no category. Open one to split it.
          </p>
        )}
      </header>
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
          <EmptyState icon="check-circle" title="Everything is sorted">
            An entry shows here while part of it has no envelope or no category.
          </EmptyState>
        ))}
      {openId && <TransactionSheet key={openId} id={openId} onClose={close} onOpen={open} />}
    </>
  );
}
