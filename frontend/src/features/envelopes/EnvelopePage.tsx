// One envelope's page: what is in it, this month's fills, spending and moves out, Fill and Move, and its register by
// day, each line with what was left in the envelope after it (like an account's page).
import { useState } from "react";
import { Link, useParams } from "react-router";

import { useCurrency, useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { Figure } from "../../components/Figure";
import form from "../../components/Forms.module.css";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { Skeleton } from "../../components/Skeleton";
import { Menu } from "../../components/Menu";
import { InBar, InBarActions } from "../../components/TopBar";
import { friendlyDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { Money } from "./EnvelopesPage";
import styles from "./Envelopes.module.css";
import { TransactionSheet } from "../transactions/TransactionSheet";
import { useOpenEntry } from "../transactions/useOpenEntry";
import { MoveSheet, type Pot } from "./MoveSheet";
import { type EnvelopeLine, type EnvelopeView, useEnvelope } from "./queries";

function title(line: EnvelopeLine): string {
  const other = line.other_name ?? "Unallocated";
  switch (line.kind) {
    case "fill":
      return "Filled from Unallocated";
    case "take_back":
      return "Back to Unallocated";
    case "move_in":
      return `Moved from ${other}`;
    case "move_out":
      return `Moved to ${other}`;
    case "refund":
      return line.payee ?? line.note ?? "Refund";
    default:
      return line.payee ?? line.note ?? "Spent";
  }
}

function Body({ view }: { view: EnvelopeView }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const [moving, setMoving] = useState<"fill" | "move" | null>(null);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  const me = view.envelope;
  const pots: Pot[] = [
    { id: null, name: "Unallocated", balance: "" },
    { id: me.category_id, name: me.name, balance: me.balance },
    ...view.others.map((o) => ({ id: o.category_id, name: o.name, balance: o.balance })),
  ];
  const days: { day: string; lines: EnvelopeLine[] }[] = [];
  for (const line of view.lines) {
    const last = days.at(-1);
    if (last?.day === line.date) last.lines.push(line);
    else days.push({ day: line.date, lines: [line] });
  }
  const facts = [
    `Filled ${money(view.filled_this_month)} this month`,
    `spent ${money(view.spent_this_month)}`,
    ...(view.moved_out_this_month !== "0.00" ? [`moved out ${money(view.moved_out_this_month)}`] : []),
  ];
  return (
    <>
      <div className={look.hero}>
        <div className={look.withTile}>
          <CategoryIconTile name={me.icon} tint={me.tint} />
          <h1 className={look.title}>{me.name}</h1>
        </div>
        <span className={look.heroNote}>In this envelope</span>
        <span className={look.figure} data-testid="envelope-figure">
          <Figure value={me.balance} />
        </span>
        <span className={look.heroNote}>{facts.join(" · ")}</span>
        {!view.closed && (
          <div className={styles.actions}>
            <button
              type="button"
              className={form.primary}
              onClick={() => {
                setMoving("fill");
              }}
            >
              <Icon name="plus" /> Fill
            </button>
            <button
              type="button"
              className={look.secondary}
              onClick={() => {
                setMoving("move");
              }}
            >
              Move
            </button>
          </div>
        )}
      </div>
      {days.length === 0 && <p className={look.muted}>Nothing has gone in or out of this envelope yet.</p>}
      {days.map(({ day, lines }) => (
        <section key={day}>
          <h2 className={styles.section}>{friendlyDate(day, today)}</h2>
          <div className={styles.list}>
            {lines.map((line, n) => {
              const inner = (
                <>
                  <span className={styles.main}>
                    <span className={styles.name}>{title(line)}</span>
                    <span className={styles.sub}>{money(line.balance)} left</span>
                  </span>
                  <Money value={line.amount} plain />
                </>
              );
              const entry = line.transaction_id;
              return entry ? (
                // An entry opens in its sheet over this page, as on a category's page (there is no
                // /transactions/:id page: that address showed "Page not found").
                <button
                  key={`${entry}-${String(n)}`}
                  type="button"
                  className={`${styles.row} ${styles.rowButton}`}
                  onClick={() => {
                    openEntry(entry);
                  }}
                >
                  {inner}
                </button>
              ) : (
                <div key={`${line.move_id ?? ""}-${String(n)}`} className={styles.row}>
                  {inner}
                </div>
              );
            })}
          </div>
        </section>
      ))}
      {openId && <TransactionSheet key={openId} id={openId} onClose={closeEntry} onOpen={openEntry} />}
      <MoveSheet
        open={moving !== null}
        onClose={() => {
          setMoving(null);
        }}
        title={moving === "fill" ? `Fill ${me.name}` : `Move from ${me.name}`}
        pots={pots}
        from={moving === "fill" ? null : me.category_id}
        to={moving === "fill" ? me.category_id : (view.others[0]?.category_id ?? null)}
      />
    </>
  );
}

/** The envelope's menu: edit it (name, icon, colour, note; deleting is on that form) and its entries month by month. */
function EnvelopeMenu({ categoryId }: { categoryId: string }) {
  const [open, setOpen] = useState(false);
  const back = encodeURIComponent(`/envelopes/${categoryId}`);
  return (
    <Menu open={open} onToggle={setOpen}>
      <Link to={`/categories/${categoryId}/edit?back=${back}`}>
        <Icon name="edit" />
        Edit envelope
      </Link>
      <Link to={`/categories/${categoryId}?back=${back}`}>
        <Icon name="calendar" />
        Spending by month
      </Link>
    </Menu>
  );
}

export function EnvelopePage() {
  const { categoryId = "" } = useParams();
  const query = useEnvelope(categoryId);
  return (
    <>
      <InBar>
        <Link className={look.back} to="/envelopes">
          <Icon name="back" />
          Envelopes
        </Link>
      </InBar>
      {query.data && (
        <InBarActions>
          <EnvelopeMenu categoryId={categoryId} />
        </InBarActions>
      )}
      {query.isError && <LoadError error={query.error} onRetry={() => void query.refetch()} />}
      {!query.data && !query.isError && <Skeleton />}
      {query.data && <Body view={query.data} />}
    </>
  );
}
