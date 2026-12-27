// The Contacts list: All · Owe you · You owe (· Archived once someone is), what is owed in all, and a row
// per person with their quiet line and what is owed either way. The words and totals are the server's
// (services/pages/contacts_view.py).
import { Link, useSearchParams } from "react-router";

import { useGrouping } from "../../hooks/currency";
import { Chips } from "../../components/Chips";
import { Figure } from "../../components/Figure";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import look from "../../components/Page.module.css";
import rows from "../../components/Rows.module.css";
import { formatMoney } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import styles from "./Contacts.module.css";
import { type ContactsView, type Show, useContacts } from "./queries";

const SHOWS: readonly Show[] = ["all", "owed", "owe", "archived"];
const isShow = (value: string | null): value is Show => value !== null && (SHOWS as readonly string[]).includes(value);

/** What a filter that leaves no one says. */
const NO_ONE: Record<Show, string> = {
  all: "No one here.",
  owed: "No one owes you.",
  owe: "You owe no one.",
  archived: "No one is archived.",
};

/** What a contact's net reads at the right: owed to you in green, what you owe in red, nothing as a dash. */
function Owed({ net }: { net: string }) {
  const grouping = useGrouping();
  if (sameAmount(net, "0")) return <span className={rows.dash}>–</span>;
  if (positive(net)) return <span className={rows.income}>{formatMoney(net, grouping)}</span>;
  return <span className={styles.out}>{formatMoney(net.replace("-", ""), grouping)}</span>;
}

function Head({ view }: { view: ContactsView }) {
  const grouping = useGrouping();
  const owed = !sameAmount(view.owed_total, "0");
  const owe = !sameAmount(view.owe_total, "0");
  return (
    <div className={look.hero} data-testid="contacts-head">
      <div className={look.heroTop}>
        <span>{view.label}</span>
      </div>
      {(owed || owe) && (
        <>
          <span className={look.figure} data-testid="contacts-figure">
            <Figure value={view.difference} />
          </span>
          <span className={look.heroNote}>
            <span>
              {owed && owe
                ? `${formatMoney(view.owed_total, grouping)} owed to you · ${formatMoney(view.owe_total, grouping)} you owe`
                : "in total"}
            </span>
          </span>
        </>
      )}
    </div>
  );
}

export function ContactsPage() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("show");
  const show: Show = isShow(asked) ? asked : "all";
  const query = useContacts(show);
  const view = query.data;
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/settings">
          <Icon name="back" />
          Settings
        </BackLink>
      </InBar>
      <div className={look.pageHead}>
        <h1>Contacts</h1>
      </div>
      {!view && <Skeleton />}
      {view && (
        <>
          {(view.everyone || view.show === "archived") && (
            <>
              <Head view={view} />
              <div className={rows.catBar}>
                <Chips
                  label="Show"
                  options={[
                    ...view.shows.map((s) => ({ value: s.key as Show, label: s.name })),
                    ...(view.has_archived ? [{ value: "archived" as Show, label: "Archived" }] : []),
                  ]}
                  value={view.show}
                  onChange={(next) => {
                    setParams(next === "all" ? new URLSearchParams() : new URLSearchParams({ show: next }));
                  }}
                />
              </div>
            </>
          )}
          {view.rows.length > 0 ? (
            <div className={rows.tile} data-list-card="">
              {view.rows.map((r) => (
                <Link key={r.id} className={rows.row} to={`/contacts/${r.id}`}>
                  <span className={rows.main}>
                    <span className={rows.name}>{r.name}</span>
                    <span className={rows.rowSub}>{r.sub}</span>
                  </span>
                  <span className={rows.amount}>
                    <Owed net={r.net} />
                  </span>
                </Link>
              ))}
            </div>
          ) : view.everyone || view.show === "archived" ? (
            <div className={look.empty}>
              <p>{NO_ONE[view.show]}</p>
            </div>
          ) : view.has_archived ? (
            <EmptyState
              icon="archive"
              title="Everyone is archived"
              action={
                <div className={styles.ways}>
                  <EmptyAction to="/contacts?show=archived" quiet>
                    Show archived
                  </EmptyAction>
                  <EmptyAction to="/contacts/new" quiet>
                    Add contact
                  </EmptyAction>
                </div>
              }
            >
              The contacts you archived are kept, with everything you did together.
            </EmptyState>
          ) : (
            <EmptyState
              icon="user"
              title="No contacts yet"
              action={<EmptyAction to="/contacts/new">Add contact</EmptyAction>}
            >
              Keep track of money you lend, borrow and share with people.
            </EmptyState>
          )}
          {view.everyone && view.show !== "archived" && (
            <Link className={look.addRow} to="/contacts/new">
              <Icon name="plus" />
              Add contact
            </Link>
          )}
        </>
      )}
    </>
  );
}
