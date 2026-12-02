// The Accounts page: the pinned accounts, then a list per type (Bank Account, Cash, Credit Card, Prepaid Wallet, in
// the person's order), each under its heading with its total. Every account is part of the budget. Closed accounts wait
// behind "Load more". Nothing scrolls sideways (the owner's choice, 2026-11-24). One + beside the title adds an account;
// the form asks for its type (the owner's choice, 2026-11-28: an add line under every list was tapped by accident).
import { useState } from "react";
import { Link } from "react-router";

import { useGrouping } from "../../app/currency";
import { Figure } from "../../components/Figure";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { formatMoney } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { AccountRows } from "./AccountRows";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import { useAccounts } from "./queries";

export function AccountsPage() {
  const grouping = useGrouping();
  const view = useAccounts();
  const [showClosed, setShowClosed] = useState(false);

  if (view.isError) return <LoadError error={view.error} onRetry={() => void view.refetch()} />;
  const page = view.data;
  return (
    <>
      <InBar>
        <h1>Accounts</h1>
      </InBar>
      {page && (
        <>
          <section className={look.hero} data-testid="accounts-hero">
            <div className={look.heroTop}>
              <span>In your accounts</span>
            </div>
            <span className={look.figure}>
              <Figure value={page.in_accounts} />
            </span>
            {!sameAmount(page.owed_on_cards, "0") && (
              <span className={look.heroNote}>
                <span>{formatMoney(page.owed_on_cards, grouping)} owed on cards</span>
              </span>
            )}
          </section>

          {page.pinned.length > 0 && (
            <section className={styles.kind}>
              <div className={styles.kindHead}>
                <h2>Pinned</h2>
              </div>
              <AccountRows cards={page.pinned} />
            </section>
          )}
          {page.kinds
            .filter((k) => showClosed || !k.all_closed)
            .map((k) => (
              <section key={k.type} className={styles.kind}>
                <div className={styles.kindHead}>
                  <h2>{k.name}</h2>
                  <p className={styles.kindTotal}>
                    <span>{formatMoney(k.total, grouping)}</span>
                    {k.owed && <small>owed</small>}
                  </p>
                </div>
                <AccountRows cards={k.cards.filter((c) => showClosed || !c.closed)} />
              </section>
            ))}
          {/* One add line after the lists, not by the title (the owner's choice, 2026-12-01). */}
          <Link className={look.addRow} to="/accounts/new">
            <Icon name="plus" />
            Add account
          </Link>

          {page.has_closed && !showClosed && (
            <p className={look.toggle}>
              <button
                type="button"
                className={look.linkButton}
                onClick={() => {
                  setShowClosed(true);
                }}
              >
                Load more
              </button>
            </p>
          )}
        </>
      )}
    </>
  );
}
