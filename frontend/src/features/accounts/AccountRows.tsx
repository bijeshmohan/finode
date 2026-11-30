// Accounts as a list: one row each (the shared Row: the name, one quiet line when there is something to say, the
// balance at the right) in one tile, ending in a line to add another. Which quiet line is the server's (a bill, no
// entries yet, none for a month); only its wording is here. Nothing scrolls sideways.

import { useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { Row } from "../../components/Row";
import { shortDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import type { AccountCardData } from "./queries";

function noteText(note: NonNullable<AccountCardData["note"]>, today: string): string {
  if (note.kind === "overdue") return "Bill overdue";
  if (note.kind === "due") return `Bill due ${note.on ? shortDate(note.on, today) : ""}`;
  if (note.kind === "empty") return "No entries yet";
  return `No entry since ${note.on ? shortDate(note.on, today) : ""}`;
}

function AccountRow({ card }: { card: AccountCardData }) {
  const grouping = useGrouping();
  const today = useToday();
  const note = card.closed ? null : card.note;
  const due = note !== null && (note.kind === "due" || note.kind === "overdue") && note.soon;
  return (
    <Row
      to={`/accounts/${card.id}`}
      icon={card.icon ?? undefined}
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
      figure={formatMoney(card.balance, grouping)}
    />
  );
}

/** Each row leads with its type's icon in a tile, as the rows of every other list do (option D of
 * https://claude.ai/artifact/7ptcgQ5kZL7HoRoajMvqwe, the owner's choice, 2026-11-30: the accounts take the stage, the
 * type's heading above them is a quiet label). */
export function AccountRows({ cards }: { cards: AccountCardData[] }) {
  return (
    <ul className={styles.list}>
      {cards.map((c) => (
        <li key={c.id}>
          <AccountRow card={c} />
        </li>
      ))}
    </ul>
  );
}
