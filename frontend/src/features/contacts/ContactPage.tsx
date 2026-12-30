// A contact's page: what they owe you or you owe them, the short-hands to the Add screen, what is open and
// what was done with them (each opening its sheet), and the menu. Who owes whom and how each row reads are the
// server's (services/pages/contacts_view.py).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { messageOf } from "../../api/messages";
import { VIEWS } from "../../api/views";
import { useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { useToast } from "../../hooks/toast";
import { Figure } from "../../components/Figure";
import { BackLink } from "../../components/BackLink";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Icon } from "../../components/Icon";
import { InBar, InBarActions } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { type HeroOpen, Menu, MenuNote, menuStyles } from "../../components/Menu";
import look from "../../components/Page.module.css";
import rows from "../../components/Rows.module.css";
import { friendlyDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import { EntrySheet } from "./EntrySheet";
import styles from "./Contacts.module.css";
import { type ContactAction, type ContactView, useContact, useContactAction } from "./queries";
import { useTabTitle } from "../../hooks/title";
import { useGoBack } from "../../hooks/trail";

const SAID = {
  archived: "Contact archived. Their history stays.",
  deleted: "Contact removed",
  restored: "Contact restored",
} as const;

function ContactMenu({ view, onError }: { view: ContactView; onError: (message: string | null) => void }) {
  const [open, setOpen] = useState<HeroOpen>(null);
  const act = useContactAction(view.id);
  const queryClient = useQueryClient();
  const toast = useToast();
  const goBack = useGoBack();
  // Dropped only once the page has closed: a page still shown would ask for the contact again and keep the answer.
  const gone = useRef(false);
  useEffect(
    () => () => {
      if (gone.current) queryClient.removeQueries({ queryKey: [...VIEWS, "contact", view.id] });
    },
    [queryClient, view.id],
  );
  const run = (action: ContactAction) => {
    onError(null);
    act.mutate(action, {
      onSuccess: (outcome) => {
        toast(SAID[outcome]);
        setOpen(null);
        if (outcome === "restored") return;
        // Gone from the list: the way back does not return to the page, and a contact removed for good is not kept to
        // come back to (dropped as this page closes, above).
        gone.current = outcome === "deleted";
        goBack("/contacts");
      },
      onError: (e) => {
        setOpen(null);
        onError(messageOf(e));
      },
    });
  };
  const owesInside = !sameAmount(view.receivable, "0") || !sameAmount(view.payable, "0");
  const owesOutside = !sameAmount(view.receivable_outside, "0") || !sameAmount(view.payable_outside, "0");
  const owes = owesInside || owesOutside;
  return (
    <Menu
      open={open === "menu"}
      onToggle={(next) => {
        setOpen(next ? "menu" : null);
      }}
    >
      <Link to={`/contacts/${view.id}/edit`}>
        <Icon name="edit" />
        Edit
      </Link>
      {!view.archived && (
        <Link to={`/contacts/${view.id}/opening`}>
          <Icon name="plus" />
          Add an opening balance
        </Link>
      )}
      {!view.archived && owesInside && (
        <Link to={`/contacts/${view.id}/forgive`}>
          <Icon name="check" />
          {!sameAmount(view.receivable, "0") ? `Forgive ${view.name}` : `${view.name} let you off`}
        </Link>
      )}
      {!view.archived && owesOutside && (
        <Link to={`/contacts/${view.id}/forgive?outside=1`}>
          <Icon name="check" />
          {!sameAmount(view.receivable_outside, "0") ? `Forgive ${view.name}` : `${view.name} let you off`} (outside the
          budget)
        </Link>
      )}
      {view.archived ? (
        <button
          type="button"
          onClick={() => {
            run("restore");
          }}
        >
          Restore {view.name}
        </button>
      ) : (
        !owes && (
          <>
            <MenuNote>Archiving hides {view.name} from new entries. What you did together stays.</MenuNote>
            <button
              type="button"
              onClick={() => {
                run("archive");
              }}
            >
              Archive
            </button>
          </>
        )
      )}
      <button
        type="button"
        className={menuStyles.danger}
        onClick={() => {
          const ask = `Remove ${view.name}? Someone you never dealt with is deleted; otherwise they are archived.`;
          if (!window.confirm(ask)) return;
          run("remove");
        }}
      >
        <Icon name="trash" />
        Remove
      </button>
    </Menu>
  );
}

export function ContactPage() {
  const { contactId = "" } = useParams();
  const query = useContact(contactId);
  const today = useToday();
  const grouping = useGrouping();
  const [error, setError] = useState<string | null>(null);
  const [opened, setOpened] = useState<{ id: string; title: string } | null>(null);
  const view = query.data;
  useTabTitle(view?.name);
  if (query.isError)
    return (
      <LoadError
        error={query.error}
        onRetry={() => void query.refetch()}
        gone={{ what: "contact", to: "/contacts", list: "Contacts" }}
      />
    );
  if (!view)
    return (
      <>
        <h1 className="sr-only">Contact</h1>
        <Skeleton />
      </>
    );
  const money = (value: string) => formatMoney(value, grouping);
  const settled = sameAmount(view.net, "0");
  const owesYou = positive(view.net);
  const go = `&back=/contacts/${view.id}`;
  // Lend and Borrow start outside the budget (the owner's rule, 2026-12-30); the form still offers both.
  const owesInside = !sameAmount(view.receivable, "0") || !sameAmount(view.payable, "0");
  const owesOutside = !sameAmount(view.receivable_outside, "0") || !sameAmount(view.payable_outside, "0");
  // Who owes whom on one side of the budget's edge, for the hero's line.
  const sideSays = (net: string, where: string) =>
    sameAmount(net, "0") ? null : `${positive(net) ? "Owes you" : "You owe"} ${money(net.replace("-", ""))} ${where}`;
  // Nothing was ever recorded with them: no ₹0 card, only what the page is for and its three ways to begin (2026-12-27).
  const unused = view.activity.length === 0 && view.open.length === 0 && settled && !owesInside && !owesOutside;
  const details = [view.phone, view.email].filter(Boolean).join(" · ");

  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/contacts">
          <Icon name="back" />
          Contacts
        </BackLink>
      </InBar>
      <InBarActions>
        <ContactMenu view={view} onError={setError} />
      </InBarActions>
      <header className={look.accountHero}>
        <div className={look.title}>
          <div className={look.names}>
            <div className={look.nameRow}>
              <h1>
                {view.name}
                {view.archived && <span className={look.badge}>archived</span>}
              </h1>
            </div>
            {details && <p className={look.sub}>{details}</p>}
          </div>
        </div>
        {error && (
          <p className={look.error} role="alert">
            {error}
          </p>
        )}
        {!unused && (
          <div className={look.heroCard}>
            <p className={look.muted}>
              {settled ? "All settled up" : owesYou ? `${view.name} owes you` : `You owe ${view.name}`}
            </p>
            <p className={look.heroBalance} data-testid="contact-figure">
              <Figure value={view.net.replace("-", "")} />
            </p>
            {owesOutside && (
              <p className={look.muted} data-testid="contact-sides">
                {[sideSays(view.inside_net, "inside the budget"), sideSays(view.outside_net, "outside the budget")]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
          </div>
        )}
      </header>

      {!view.archived && !unused && (
        <div className={styles.shortHands}>
          <Link to={`/transactions/new?mode=split&with=${view.id}${go}`}>Expense</Link>
          <Link to={`/transactions/new?move=lend&with=${view.id}&outside=1${go}`}>Lend</Link>
          <Link to={`/transactions/new?move=borrow&with=${view.id}&outside=1${go}`}>Borrow</Link>
          {owesInside && <Link to={`/transactions/new?move=settle&with=${view.id}${go}`}>Settle</Link>}
          {owesOutside && (
            <Link to={`/transactions/new?move=settle&with=${view.id}&outside=1${go}`}>
              {owesInside ? "Settle outside" : "Settle"}
            </Link>
          )}
        </div>
      )}

      {view.open.length > 0 && (
        <>
          <div className={look.sectionHead}>
            <h2>Open</h2>
          </div>
          <div className={rows.tile} data-list-card="">
            {view.open.map((o) => (
              <button
                key={o.transaction_id}
                type="button"
                className={`${rows.row} ${styles.rowButton}`}
                onClick={() => {
                  setOpened({ id: o.transaction_id, title: o.name });
                }}
              >
                <span className={rows.main}>
                  <span className={rows.name}>{o.name}</span>
                  <span className={rows.rowSub}>
                    {friendlyDate(o.date, today)}
                    {o.who && ` · ${o.who}`}
                    {o.outside && " · outside the budget"}
                    {o.settled !== null && ` · ${money(o.settled)} of ${money(o.original)} paid`}
                  </span>
                </span>
                <span className={rows.amount}>
                  <span className={o.receivable ? rows.income : styles.out}>{money(o.outstanding)}</span>
                </span>
              </button>
            ))}
          </div>
        </>
      )}

      {!unused && (
        <div className={look.sectionHead}>
          <h2>Activity</h2>
        </div>
      )}
      {view.activity.length > 0 ? (
        <>
          <div className={rows.tile} data-list-card="">
            {view.activity.map((a) => (
              <button
                key={a.transaction_id}
                type="button"
                className={`${rows.row} ${styles.rowButton}`}
                onClick={() => {
                  setOpened({ id: a.transaction_id, title: a.title });
                }}
              >
                <span className={rows.main}>
                  <span className={rows.name}>{a.title}</span>
                  <span className={rows.rowSub}>
                    {friendlyDate(a.date, today)}
                    {a.sub && ` · ${a.sub}`}
                    {a.outside && " · outside the budget"}
                  </span>
                </span>
                <span className={rows.amount}>
                  <span className={a.income ? rows.income : undefined}>{money(a.amount)}</span>
                </span>
              </button>
            ))}
          </div>
          {view.more_activity > 0 && (
            <p className={styles.hint}>
              {view.more_activity} older entr{view.more_activity === 1 ? "y" : "ies"} not shown.
            </p>
          )}
        </>
      ) : unused ? (
        <EmptyState
          icon="user"
          title={`Nothing with ${view.name} yet`}
          action={
            !view.archived && (
              <div className={styles.first}>
                <EmptyAction to={`/transactions/new?mode=split&with=${view.id}${go}`}>Expense</EmptyAction>
                <EmptyAction to={`/transactions/new?move=lend&with=${view.id}&outside=1${go}`} quiet>
                  Lend
                </EmptyAction>
                <EmptyAction to={`/transactions/new?move=borrow&with=${view.id}&outside=1${go}`} quiet>
                  Borrow
                </EmptyAction>
              </div>
            )
          }
        >
          {view.archived
            ? "They were archived before anything was recorded."
            : "Share an expense, or note what you lend or borrow, to see who owes whom."}
        </EmptyState>
      ) : (
        <div className={look.empty}>
          <p>Nothing yet with {view.name}.</p>
        </div>
      )}

      {opened && (
        <EntrySheet
          contactId={view.id}
          name={view.name}
          transactionId={opened.id}
          title={opened.title}
          onClose={() => {
            setOpened(null);
          }}
        />
      )}
    </>
  );
}
