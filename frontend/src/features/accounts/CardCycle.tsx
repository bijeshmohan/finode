// The top of a card's page, one billing cycle at a time (the owner's choice, 2026-11-29; without a card since 2026-12-29).
// It follows the cycle chosen on the bars: this cycle is what was spent in it, with what is owed in all and the last bill
// to pay; a closed cycle is its statement, and the latest one what is left to pay of it. The figures are the server's
// (`AccountView.cycle`, `AccountView.bill`).
import type { ReactNode } from "react";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { Figure } from "../../components/Figure";
import { type Fact, FactLine, PageHero } from "../../components/PageHero";
import { shortDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import { CardBill } from "./CardBill";
import type { AccountView } from "./queries";

type Cycle = NonNullable<AccountView["cycle"]>;

export function CardCycle({
  view,
  cycle,
  children,
}: {
  view: AccountView;
  cycle: Cycle;
  /** The bills as bars. */
  children?: ReactNode;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  const { bill } = view;
  const latest = cycle.latest_statement && bill;
  const facts: Fact[] = cycle.current
    ? [{ words: "Spent so far" }, ...(bill ? [{ figure: money(bill.owed_total), words: "owed in all" }] : [])]
    : [
        { words: "Statement" },
        { figure: money(cycle.spent), words: "spent" },
        { figure: money(cycle.paid), words: "paid" },
      ];
  const since: Fact[] = latest
    ? [
        { figure: money(bill.paid_since), words: "paid since" },
        ...(sameAmount(bill.rounded_by, "0") ? [] : [{ figure: money(bill.rounded_by), words: "rounded" }]),
        ...(positive(bill.bill) ? [] : [{ words: "nothing left to pay" }]),
      ]
    : [];
  return (
    <PageHero
      label="Balance and bill"
      figure={<Figure value={cycle.current ? cycle.spent : (cycle.statement_balance ?? "0")} />}
    >
      <FactLine facts={facts} />
      {latest ? (
        <FactLine facts={since} />
      ) : (
        !cycle.current &&
        cycle.due_date && <FactLine facts={[{ words: `Was due ${shortDate(cycle.due_date, today)}` }]} />
      )}
      {cycle.current ? <CardBill view={view} /> : latest && <CardBill view={view} left />}
      {children}
    </PageHero>
  );
}
