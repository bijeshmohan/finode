// The hero of a Bank Account, Cash or Prepaid Wallet, one month at a time (the owner's choice, 2026-11-29: option A of
// https://claude.ai/artifact/8MYimQXEbKfToBDbZrRNxj). The month pill sits in the card's top row, as on Home, and the
// card follows it: the balance at the month's end (today for this month), what it started at, and the money that came
// in and went out. The figures are the server's (`AccountView.month`).
import { useCurrency, useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { Figure } from "../../components/Figure";
import { MonthPill } from "../../components/MonthPill";
import { shortDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { positive } from "../../lib/split";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import type { AccountView } from "./queries";

type Month = NonNullable<AccountView["month"]>;

/** The last day of a `YYYY-MM` month, as `YYYY-MM-DD`. */
function lastDay(month: string): string {
  const [year = 0, number = 1] = month.split("-").map(Number);
  return `${month}-${String(new Date(Date.UTC(year, number, 0)).getUTCDate()).padStart(2, "0")}`;
}

export function AccountMonth({
  month,
  onMonth,
}: {
  month: Month;
  /** A `YYYY-MM` month to show, or null for this one. */
  onMonth: (month: string | null) => void;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const money = (value: string) => formatMoney(value, grouping);
  const thisMonth = today.slice(0, 7);
  const day = (iso: string) => shortDate(iso, today);
  return (
    <section className={look.heroCard} aria-label="Balance">
      <div className={look.heroTop}>
        <span>Balance</span>
        <MonthPill
          month={month.month}
          max={thisMonth}
          onChange={(chosen) => {
            onMonth(chosen === thisMonth ? null : chosen);
          }}
        />
      </div>
      <p className={look.heroBalance}>
        <Figure value={month.closing} />
      </p>
      <p className={styles.cycleNote}>
        {month.current ? "Today" : `On ${day(lastDay(month.month))}`} · {withCurrency(money(month.opening), code)} on{" "}
        {day(`${month.month}-01`)}
      </p>
      <dl className={`${styles.billRows} ${styles.monthRows}`}>
        <div>
          <dt>Money in</dt>
          {/* Green and "+" only for money that came in: a month with none reads a plain 0.00. */}
          <dd className={positive(month.money_in) ? styles.moneyIn : undefined}>
            {positive(month.money_in) ? "+" : ""}
            {money(month.money_in)}
          </dd>
        </div>
        <div>
          <dt>Money out</dt>
          <dd>{money(month.money_out)}</dd>
        </div>
      </dl>
    </section>
  );
}
