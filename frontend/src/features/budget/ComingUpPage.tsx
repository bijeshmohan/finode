// Coming up: until when, what it comes to and how many payments touch the budget's accounts, then the
// days, soonest first. A row opens its entry's edit screen and comes back here.
// Each row's words and a day's total are the server's (services/pages/coming_up_view.py).

import { useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { Figure } from "../../components/Figure";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import { Row } from "../../components/Row";
import { RowLine } from "../../components/RowLine";
import { SignedAmount } from "../../components/SignedAmount";
import { friendlyDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { KIND_SIGN, KIND_TONE } from "../../components/entries/TransactionList";
import list from "../../components/entries/TransactionList.module.css";
import { useComingDays } from "./queries";

export function ComingUpPage() {
  const query = useComingDays();
  const today = useToday();
  const grouping = useGrouping();
  const view = query.data;
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/envelopes">
          <Icon name="back" />
          Envelopes
        </BackLink>
      </InBar>
      <div className={look.pageHead}>
        <h1>Coming up</h1>
      </div>
      {!view && <Skeleton />}
      {view &&
        (view.days.length > 0 ? (
          <>
            <div className={look.hero}>
              <div className={look.heroTop}>
                <span>Until {friendlyDate(view.through, today)}</span>
              </div>
              {view.total !== null && (
                <span className={look.figure} data-testid="coming-figure">
                  <Figure value={view.total} />
                </span>
              )}
              <span className={look.heroNote}>
                <span>
                  {view.count === 1
                    ? "1 payment that touches your budget accounts"
                    : `${String(view.count)} payments that touch your budget accounts`}
                </span>
              </span>
            </div>
            <div className={list.list}>
              {view.days.map((day) => (
                <section key={day.date}>
                  <h3 className={list.dayHead}>
                    <span>{friendlyDate(day.date, today)}</span>
                    {day.total !== null && <span className={list.dayTotal}>{formatMoney(day.total, grouping)}</span>}
                  </h3>
                  <ul className={list.tile} data-list-card="">
                    {day.rows.map((r) => (
                      <li key={r.transaction_id}>
                        <Row
                          icon={r.icon}
                          tint={r.tint}
                          bare
                          title={r.title}
                          detail={r.line.length > 0 ? <RowLine line={r.line} /> : undefined}
                          figure={<SignedAmount value={r.amount} sign={KIND_SIGN[r.kind]} />}
                          figureTone={KIND_TONE[r.kind]}
                          to={`/transactions/${r.transaction_id}/edit?back=/budget/coming-up`}
                        />
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </>
        ) : (
          <EmptyState icon="check-circle" title="Nothing is coming up">
            A transaction dated later this month shows here.
          </EmptyState>
        ))}
    </>
  );
}
