// The Accounts page (every amount signed, +₹ held and −₹ owed: the owner's choice, 2026-12-07): net worth as its figure (every account at what was paid, people's included; the "i" shows the
// sum), then the pinned accounts, then a list per type (Cash, Credit, Reserve, Loan, in the person's order), each
// under its heading with its total. Closed accounts wait
// behind "Load more". Nothing scrolls sideways (the owner's choice, 2026-11-24). One + beside the title adds an account;
// the form asks for its type (the owner's choice, 2026-11-28: an add line under every list was tapped by accident).
import { useState } from "react";
import { Link } from "react-router";

import { useSignedMoney } from "../../app/currency";
import { CalcButton, CalcPanel } from "../../components/CalcInfo";
import { Figure } from "../../components/Figure";
import { SignedAmount } from "../../components/SignedAmount";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { signOf } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { AccountRows, owedSign } from "./AccountRows";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import { useAccounts } from "./queries";

export function AccountsPage() {
  const money = useSignedMoney();
  const view = useAccounts();
  const [showClosed, setShowClosed] = useState(false);
  const [explaining, setExplaining] = useState(false);

  if (view.isError) return <LoadError error={view.error} onRetry={() => void view.refetch()} />;
  const page = view.data;
  return (
    <>
      <InBar>
        <h1>Accounts</h1>
      </InBar>
      {!page && <Skeleton />}
      {page && (
        <>
          <section className={look.hero} data-testid="accounts-hero">
            <div className={look.heroTop}>
              <div className={styles.calcRow}>
                <span>Net worth</span>
                <CalcButton
                  what="net worth"
                  open={explaining}
                  onToggle={() => {
                    setExplaining((open) => !open);
                  }}
                />
              </div>
            </div>
            <span className={look.figure} data-testid="net-worth">
              <Figure value={page.net_worth} sign={signOf(page.net_worth)} />
            </span>
            <span className={look.heroNote}>
              <span>
                {money(page.in_accounts, signOf(page.in_accounts))} in your accounts
                {!sameAmount(page.owed_on_cards, "0") &&
                  ` · ${money(page.owed_on_cards, owedSign(page.owed_on_cards, true))} on cards`}
              </span>
            </span>
            {explaining && (
              <CalcPanel
                lines={page.net_worth_lines
                  .filter((l) => !sameAmount(l.amount, "0"))
                  .map((l) => ({ label: l.name, amount: l.amount, sign: l.owed ? "−" : "+" }))}
                totalLabel="Net worth"
                total={page.net_worth}
                note="Everything you own less everything you owe, inside the budget or not, at what you paid: funds and shares are not valued at today's prices."
              />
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
                    <span>
                      <SignedAmount value={k.total} sign={owedSign(k.total, k.owed)} />
                    </span>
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
