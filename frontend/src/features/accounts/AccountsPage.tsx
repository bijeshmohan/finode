// The Accounts page (every amount signed, +₹ held and −₹ owed: the owner's choice, 2026-12-07): net worth as its figure (every account at what was paid, people's included; the "i" shows the
// sum) with a key under it (Budget by a blue dot, Savings and loans by a grey one), then the pinned accounts, then a
// list per type (Cash, Credit, Reserve, Loan, in the person's order), each under its heading, led by the type's icon
// in blue or grey, with its total (the owner's choice, 2026-12-14); what people owe you or you owe them counts in it, as one
// People row (2026-12-22). Closed accounts wait
// behind "Load more". Nothing scrolls sideways (the owner's choice, 2026-11-24). One + beside the title adds an account;
// the form asks for its type (the owner's choice, 2026-11-28: an add line under every list was tapped by accident).
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useSignedMoney } from "../../hooks/currency";
import { CalcButton, CalcPanel } from "../../components/CalcInfo";
import { CategoryGlyph } from "../../components/CategoryIcon";
import { Figure } from "../../components/Figure";
import { SignedAmount } from "../../components/SignedAmount";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { Row } from "../../components/Row";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { signOf } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { AccountRows, budgetTint, owedSign } from "./AccountRows";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import { type AccountsView, useAccounts } from "./queries";

/** What each type is for, said only before the first account: a type can never be changed later. */
const TYPE_SAYS: Record<string, string> = {
  "assets.cash": "Bank accounts, cash and wallets",
  "liabilities.cards": "Credit cards",
  "assets.investment": "Funds, shares, deposits, EPF",
  "liabilities.loan": "Home, car and other loans",
};

/** No account at all, closed ones and people's included. */
function isNew(page: AccountsView): boolean {
  return page.pinned.length === 0 && page.kinds.every((k) => k.cards.length === 0 && sameAmount(k.people, "0"));
}

/** Before the first account: the four types, each opening the form on it, instead of a page of zeros (the owner's
 * choice, 2026-12-25). */
function FirstAccount({ page }: { page: AccountsView }) {
  return (
    <>
      <p className={styles.firstSays}>Add the places your money is. Pick one to start; you can add the rest later.</p>
      <ul className={styles.list} data-list-card="">
        {page.kinds.map((k) => (
          <li key={k.type}>
            <Row
              to={`/accounts/new?type=${k.type}`}
              icon={k.icon}
              tint={budgetTint(k.in_budget)}
              bare
              title={k.name}
              detail={TYPE_SAYS[k.type]}
              figure={
                <span className={styles.add}>
                  <Icon name="plus" />
                </span>
              }
            />
          </li>
        ))}
      </ul>
    </>
  );
}

export function AccountsPage() {
  const money = useSignedMoney();
  const view = useAccounts();
  // In the address, so that coming back to the page finds the closed accounts still listed.
  const [params, setParams] = useSearchParams();
  const showClosed = params.has("closed");
  const [explaining, setExplaining] = useState(false);

  if (view.isError) return <LoadError error={view.error} onRetry={() => void view.refetch()} />;
  const page = view.data;
  return (
    <>
      <InBar>
        <h1>Accounts</h1>
      </InBar>
      {!page && <Skeleton />}
      {page && isNew(page) && <FirstAccount page={page} />}
      {page && !isNew(page) && (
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
            {/* The key (the owner's choice, 2026-12-14): what the budget's accounts come to, by a blue dot, and what
                Reserve and Loan come to, by a grey one; the type icons below take the same colours. */}
            <span className={styles.key} data-testid="accounts-key">
              <span>
                <i className={styles.inBudget} aria-hidden="true" />
                Budget {money(page.in_budget, signOf(page.in_budget))}
              </span>
              <span>
                <i className={styles.offBudget} aria-hidden="true" />
                Savings and loans {money(page.outside_budget, signOf(page.outside_budget))}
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

          {/* Transactions has no tab: this is the way to it on a phone (2026-12-23, when Home was put off). */}
          <ul className={`${styles.list} ${styles.all}`} data-list-card="">
            <li>
              <Row to="/transactions" bare title="All transactions" />
            </li>
          </ul>

          {page.pinned.length > 0 && (
            <section className={styles.kind}>
              <div className={styles.kindHead}>
                <h2>Pinned</h2>
              </div>
              <AccountRows cards={page.pinned} withIcons />
            </section>
          )}
          {page.kinds
            .filter((k) => showClosed || !k.all_closed)
            .map((k) => (
              <section key={k.type} className={styles.kind}>
                <div className={styles.kindHead}>
                  <span className={styles.kindIcon}>
                    <CategoryGlyph name={k.icon} tint={budgetTint(k.in_budget)} />
                  </span>
                  <h2>{k.name}</h2>
                  <p className={styles.kindTotal}>
                    <span>
                      <SignedAmount value={k.total} sign={owedSign(k.total, k.owed)} />
                    </span>
                  </p>
                </div>
                <AccountRows
                  cards={k.cards.filter((c) => showClosed || !c.closed)}
                  people={sameAmount(k.people, "0") ? undefined : { amount: k.people, owed: k.owed }}
                />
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
                  setParams({ closed: "1" }, { replace: true, preventScrollReset: true });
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
