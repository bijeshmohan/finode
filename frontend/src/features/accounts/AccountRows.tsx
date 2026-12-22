// Accounts as a list: one row each (the shared Row: the name and the balance at the right, nothing under them: the
// owner's choice, 2026-12-15; a card's bill is on its own page) in one tile. Nothing scrolls sideways.

import { Row } from "../../components/Row";
import { SignedAmount } from "../../components/SignedAmount";
import { signOf } from "../../lib/money";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import type { AccountCardData } from "./queries";

/** A balance signed as it stands for the person: what an account holds is "+", what a card or a loan owes is "−" (and
 * either the other way when it has gone past zero). */
export function owedSign(balance: string, owed: boolean) {
  const sign = signOf(balance);
  if (!owed || sign === "") return sign;
  return sign === "+" ? "−" : "+";
}

/** The budget's colour and the rest's (the owner's choice, 2026-12-14): a type's icon is drawn in the blue tile ink when
 * it is part of the budget (Cash, Credit), in the slate (grey) one when it is not (Reserve, Loan). */
export function budgetTint(inBudget: boolean): string {
  return inBudget ? "blue" : "slate";
}

function AccountRow({ card, withIcon }: { card: AccountCardData; withIcon: boolean }) {
  return (
    <Row
      to={`/accounts/${card.id}`}
      icon={withIcon ? (card.icon ?? undefined) : undefined}
      tint={budgetTint(card.in_budget)}
      bare
      title={
        <>
          {card.name}
          {card.closed && (
            <>
              {" "}
              <span className={look.badge}>closed</span>
            </>
          )}
        </>
      }
      figure={<SignedAmount value={card.balance} sign={owedSign(card.balance, card.owed)} />}
    />
  );
}

/** Under its type's heading an account is just its name and balance: the type's icon is on the heading, once (the
 * owner's choice, 2026-12-14). Where types mix (Pinned) each row leads with its type's bare icon, `withIcons`.
 * `people`: what people owe you (or you owe them) on accounts of this type, one last row that opens People, so that the
 * rows add up to the type's total (the owner's choice, 2026-12-22). */
export function AccountRows({
  cards,
  withIcons = false,
  people,
}: {
  cards: AccountCardData[];
  withIcons?: boolean;
  people?: { amount: string; owed: boolean } | undefined;
}) {
  return (
    <ul className={styles.list} data-list-card="">
      {cards.map((c) => (
        <li key={c.id}>
          <AccountRow card={c} withIcon={withIcons} />
        </li>
      ))}
      {people && (
        <li>
          <Row
            to="/people"
            bare
            title="People"
            figure={<SignedAmount value={people.amount} sign={owedSign(people.amount, people.owed)} />}
          />
        </li>
      )}
    </ul>
  );
}
