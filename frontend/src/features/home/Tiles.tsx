// Home's tiles under the hero (the owner's choice, 2026-12-13: the blend of directions A and B of
// /mnt/project-files/home-screen): Next 7 days, Where it went with the categories worth a look and one comparison
// with last month, and net worth as one slim row. Every figure is the server's (/api/views/home).
import { Link } from "react-router";

import { useCurrency, useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { CategoryIcon, iconTint } from "../../components/CategoryIcon";
import { Icon } from "../../components/Icon";
import { Row } from "../../components/Row";
import { SignedAmount } from "../../components/SignedAmount";
import { friendlyDate } from "../../lib/dates";
import { signedMoney, signOf, type Sign } from "../../lib/money";
import type { HomeView } from "./queries";
import styles from "./Home.module.css";

type Soon = NonNullable<HomeView["soon"]>;

function sign(kind: string): Sign {
  return kind === "income" ? "+" : kind === "expense" ? "−" : "";
}

export function NextDays({ soon }: { soon: Soon }) {
  const today = useToday();
  const grouping = useGrouping();
  const code = useCurrency();
  return (
    <section className={styles.card} aria-labelledby="home-soon">
      <div className={styles.cardHead}>
        <h2 id="home-soon">Next 7 days</h2>
        <Link className={styles.quietLink} to="/budget/coming-up">
          Coming up ›
        </Link>
      </div>
      <div className={styles.list}>
        {soon.rows.map((r) => {
          const day = friendlyDate(r.date, today);
          const line = r.line.map((p) => p.joint + p.text).join("");
          const detail = r.bill ? (r.date < today ? `Was due ${day}` : `Due ${day}`) : line ? `${day} · ${line}` : day;
          const pay =
            r.bill && r.account_id ? { to: `/transactions/new?pay=${r.account_id}&amount=${r.amount}&back=/` } : {};
          return (
            <Row
              {...pay}
              key={`${r.date}-${r.title}-${r.amount}`}
              icon={r.icon}
              tint={r.tint}
              title={r.title}
              detail={detail}
              figure={<SignedAmount value={r.amount} sign={sign(r.kind)} />}
              figureTone={r.kind === "income" ? "in" : "plain"}
            />
          );
        })}
      </div>
      {signOf(soon.going_out) !== "" && (
        <p className={styles.foot}>
          <Icon name="check" />
          <span>
            Your bank and cash will still hold <b>{signedMoney(soon.cash_after, grouping, code, "")}</b>
          </span>
        </p>
      )}
    </section>
  );
}

export function WhereItWent({ view }: { view: HomeView }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const money = (value: string) => signedMoney(value, grouping, code, "");
  const insight = view.insight;
  return (
    <section className={styles.card} aria-labelledby="home-where">
      <div className={styles.cardHead}>
        <h2 id="home-where">Where it went</h2>
        <Link className={styles.quietLink} to={`/categories?month=${view.month}`}>
          Categories ›
        </Link>
      </div>
      <div className={styles.split} aria-hidden="true">
        {view.where.map((s) => (
          <i key={s.category_id ?? "other"} data-tint={s.tint ?? iconTint(s.icon)} style={{ flexGrow: s.part }} />
        ))}
      </div>
      <ul className={styles.legend}>
        {view.where.map((s) => (
          <li key={s.category_id ?? "other"}>
            <i data-tint={s.tint ?? iconTint(s.icon)} />
            {s.name} <span>{money(s.amount)}</span>
          </li>
        ))}
      </ul>
      {view.watch.length > 0 && (
        <div className={`${styles.list} ${styles.watch}`}>
          {view.watch.map((w) => {
            const over = signOf(w.left) === "−";
            return (
              <Row
                key={w.category_id}
                icon={w.icon}
                tint={w.tint}
                title={w.name}
                detail={`${money(w.spent)} of ${money(w.of)}`}
                figure={over ? `${money(w.left)} over` : `${money(w.left)} left`}
                figureTone={over ? "out" : "plain"}
                to={`/categories/${w.category_id}?month=${view.month}`}
              />
            );
          })}
        </div>
      )}
      {insight && (
        <p className={styles.foot}>
          <span data-tint={insight.tint ?? iconTint(insight.icon)} className={styles.insightIcon}>
            <CategoryIcon name={insight.icon} size={20} />
          </span>
          <span>
            {insight.name} is{" "}
            <b>
              {money(insight.difference)} {insight.less ? "less" : "more"}
            </b>{" "}
            than by this day in {insight.last_month_name}
          </span>
        </p>
      )}
    </section>
  );
}

export function NetWorth({ worth }: { worth: NonNullable<HomeView["worth"]> }) {
  const change = signOf(worth.change);
  return (
    <section className={`${styles.card} ${styles.slim}`} aria-label="Net worth">
      <Row
        icon="landmark"
        tint="slate"
        title="Net worth"
        detail={
          change === "" ? (
            "With Reserve and Loan"
          ) : (
            <span className={change === "+" ? styles.up : undefined}>
              <SignedAmount value={worth.change} sign={change} /> this month
            </span>
          )
        }
        figure={<SignedAmount value={worth.total} sign={signOf(worth.total) === "−" ? "−" : ""} />}
        to="/accounts"
      />
    </section>
  );
}
