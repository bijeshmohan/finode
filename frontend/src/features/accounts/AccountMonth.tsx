// The top of an account that shows a month at a time (the owner's choice, 2026-11-29; without a card since 2026-12-29):
// the balance at the month's end (today for this month), and in one line the money that came in and went out. What is
// owed (a loan) is signed "−", and says what was added and repaid. The figures are the server's (`AccountView.month`).
import type { ReactNode } from "react";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { Figure } from "../../components/Figure";
import { FactLine, PageHero } from "../../components/PageHero";
import { asOf } from "../../lib/dates";
import { formatMoney, signedMoney, withCurrency } from "../../lib/money";
import { positive } from "../../lib/split";
import { owedSign } from "./AccountRows";
import type { AccountView } from "./queries";

type Month = NonNullable<AccountView["month"]>;

export function AccountMonth({
  month,
  children,
}: {
  month: Month;
  /** What else is said: a card's bill or how to see it, and the months as bars. */
  children?: ReactNode;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  // Green and "+" only for money that came in: a month with none reads a plain 0.
  const came = positive(month.money_in) && !month.owed;
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <PageHero label="Balance" figure={<Figure value={month.closing} sign={owedSign(month.closing, month.owed)} />}>
      <FactLine
        facts={[
          ...(month.current ? [] : [{ words: asOf(month.month, today) }]),
          {
            figure: came ? signedMoney(month.money_in, grouping, code, "+") : money(month.money_in),
            words: month.owed ? "added" : "in",
            came,
          },
          { figure: money(month.money_out), words: month.owed ? "repaid" : "out" },
        ]}
      />
      {children}
    </PageHero>
  );
}
