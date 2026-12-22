// Who a bill you paid was shared with, on its details sheet (2026-12-22): each person with their share, and whether it
// has been paid back. A bill recorded before that may be one a friend paid part of: then you owe them.
import { Link } from "react-router";

import type { components } from "../../api/schema";
import { useSignedMoney } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import rows from "../../components/Rows.module.css";
import { shortDate } from "../../lib/dates";
import { positive, sameAmount } from "../../lib/split";
import sort from "../sort/Sort.module.css";

type Shared = components["schemas"]["SharedWithRead"];
type Person = Shared["people"][number];

/** "Your share is ₹1,000. Asha still owes you ₹1,000." */
export function stillOwed(shared: Shared, money: (amount: string) => string): string {
  const owing = shared.people.filter((p) => p.direction === "receivable" && positive(p.outstanding));
  const yours = `Your share is ${money(shared.your_share)}.`;
  if (owing.length === 0) return yours;
  const [first] = owing;
  const who = owing.length === 1 && first ? `${first.name} still owes` : `${String(owing.length)} people still owe`;
  return `${yours} ${who} you ${money(shared.still_owed)}.`;
}

function standing(p: Person, today: string, money: (amount: string) => string): string {
  if (positive(p.outstanding)) {
    const word = p.direction === "payable" ? "You owe them" : "Owes you";
    return sameAmount(p.outstanding, p.share) ? word : `${word} ${money(p.outstanding)}`;
  }
  if (p.settled_on === null) return "Nothing owed";
  const day = shortDate(p.settled_on, today);
  return p.direction === "payable" ? `You paid them back · ${day}` : `Paid you back · ${day}`;
}

export function SharedWith({ shared, today }: { shared: Shared; today: string }) {
  const cash = useSignedMoney();
  return (
    <section className={sort.part} aria-label="Split with">
      <div className={sort.partHead}>
        <h3>Split with</h3>
      </div>
      <div className={rows.tile}>
        {shared.people.map((p) => (
          <Link key={p.contact_id} className={rows.row} to={`/people/${p.contact_id}`}>
            <CategoryIconTile name="user" />
            <span className={rows.main}>
              <span className={rows.name}>{p.name}</span>
              <span className={rows.rowSub}>{standing(p, today, (amount) => cash(amount, ""))}</span>
            </span>
            <span className={rows.amount}>{cash(p.share, "")}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
