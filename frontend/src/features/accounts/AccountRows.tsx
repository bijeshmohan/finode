// Accounts as a list: one row each (the shared Row: the name, one quiet line when there is something to say, the
// balance at the right) in one tile, ending in a line to add another. Which quiet line is the server's (a bill, no
// entries yet, none for a month); only its wording is here. Nothing scrolls sideways.

import { useToday } from "../../app/session";
import { Row } from "../../components/Row";
import { SignedAmount } from "../../components/SignedAmount";
import { shortDate } from "../../lib/dates";
import { signOf } from "../../lib/money";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import type { AccountCardData } from "./queries";

function noteText(note: NonNullable<AccountCardData["note"]>, today: string): string {
  if (note.kind === "overdue") return "Bill overdue";
  if (note.kind === "due") return `Bill due ${note.on ? shortDate(note.on, today) : ""}`;
  if (note.kind === "empty") return "No entries yet";
  return `No entry since ${note.on ? shortDate(note.on, today) : ""}`;
}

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
  const today = useToday();
  const note = card.closed ? null : card.note;
  const due = note !== null && (note.kind === "due" || note.kind === "overdue") && note.soon;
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
      detail={note ? <span className={due ? styles.due : undefined}>{noteText(note, today)}</span> : undefined}
      figure={<SignedAmount value={card.balance} sign={owedSign(card.balance, card.owed)} />}
    />
  );
}

/** Under its type's heading an account is just its name and balance: the type's icon is on the heading, once (the
 * owner's choice, 2026-12-14). Where types mix (Pinned) each row leads with its type's bare icon, `withIcons`. */
export function AccountRows({ cards, withIcons = false }: { cards: AccountCardData[]; withIcons?: boolean }) {
  return (
    <ul className={styles.list} data-list-card="">
      {cards.map((c) => (
        <li key={c.id}>
          <AccountRow card={c} withIcon={withIcons} />
        </li>
      ))}
    </ul>
  );
}
