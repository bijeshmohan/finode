// One transaction's details, in the sheet over a list: everything about it on one slip (Slip.tsx), with Edit and a "…"
// menu (Repeat, Related, Delete) at its top. Splitting its categories or envelopes takes the slip's place
// (features/sort). Delete asks first and is for good.
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";

import { messageOf } from "../../api/messages";
import { Icon } from "../../components/Icon";
import { Menu, menuStyles } from "../../components/Menu";
import { Sheet } from "../../components/Sheet";
import { type Splitting, SplitPanel } from "../sort/Parts";
import { type Details, useDeleteTransaction, useTransactionDetails } from "./queries";
import { Slip } from "./Slip";
import styles from "./TransactionSheet.module.css";

const ASK = "Delete this transaction? Account balances will change. This cannot be undone.";

interface SheetProps {
  id: string;
  onClose: () => void;
  /** Open another entry's details (a related one) in the same sheet. */
  onOpen: (id: string) => void;
}

export function TransactionSheet({ id, onClose, onOpen }: SheetProps) {
  const details = useTransactionDetails(id);
  const failed = details.isError;
  useEffect(() => {
    if (failed) onClose();
  }, [failed, onClose]);

  return (
    <Sheet open onClose={onClose} title="Transaction details" showTitle={false} panelOnWide>
      {details.data ? (
        <Content details={details.data} onClose={onClose} onOpen={onOpen} />
      ) : (
        <div className={styles.placeholder} aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      )}
    </Sheet>
  );
}

function Content({
  details: d,
  onClose,
  onOpen,
}: {
  details: Details;
  onClose: () => void;
  onOpen: (id: string) => void;
}) {
  const remove = useDeleteTransaction();
  const location = useLocation();
  const [splitting, setSplitting] = useState<Splitting | null>(null);
  const [menu, setMenu] = useState(false);
  const { row } = d;
  // Saving the edit comes back to the page under this sheet (an account, a category, Transactions), with the sheet closed.
  const under = new URLSearchParams(location.search);
  under.delete("open");
  const underSearch = under.toString();
  const back = location.pathname + (underSearch ? `?${underSearch}` : "");

  if (splitting) {
    return (
      <SplitPanel
        what={splitting}
        transactionId={row.id}
        categories={d.categories}
        envelopes={d.envelopes}
        onDone={() => {
          setSplitting(null);
        }}
      />
    );
  }

  // What was done with a person is changed and reversed from their page; only the bill itself is edited here.
  const actions =
    d.person && !d.loan_like ? (
      <Link className={styles.button} to={`/people/${d.person.id}`}>
        Open {d.person.name}
      </Link>
    ) : (
      <div className={styles.actions}>
        <Link className={styles.button} to={`/transactions/${row.id}/edit?back=${encodeURIComponent(back)}`}>
          Edit
        </Link>
        {!d.person && (
          <Menu open={menu} onToggle={setMenu}>
            <Link to={`/transactions/new?repeat=${row.id}`}>
              <Icon name="repeat" />
              Repeat
            </Link>
            <Link to={`/transactions/new?related=${row.id}`}>
              <Icon name="link" />
              Related
            </Link>
            <button
              type="button"
              className={menuStyles.danger}
              disabled={remove.isPending}
              onClick={() => {
                if (!window.confirm(ASK)) return;
                setMenu(false);
                remove.mutate(row.id, { onSuccess: onClose });
              }}
            >
              <Icon name="trash" />
              Delete
            </button>
          </Menu>
        )}
      </div>
    );

  return (
    <>
      <Slip details={d} onSplit={setSplitting} onOpen={onOpen} actions={actions} />
      {remove.isError && (
        <p className={styles.error} role="alert">
          {messageOf(remove.error)}
        </p>
      )}
    </>
  );
}
