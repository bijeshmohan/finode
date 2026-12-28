// An account's (or a group's) own page: the month (or a card's billing cycle) on the line under its name, its balance, a
// card's bill, a group's accounts as a list,
// what is dated ahead, and its entries with the running balance, loaded as the page scrolls. The "…" menu
// (edit, close or reopen) sits in the top bar, so a long name has the whole width.
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useCurrency, useGrouping } from "../../hooks/currency";
import { useNewEntryHere } from "../../hooks/newEntry";
import { useToast } from "../../hooks/toast";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { Figure } from "../../components/Figure";
import { BackLink } from "../../components/BackLink";
import { EmptyMonth, EmptyPeriod } from "../../components/EmptyPeriod";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Icon } from "../../components/Icon";
import { InBar, InBarActions } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { LoadsMore } from "../../components/LoadsMore";
import { Skeleton } from "../../components/Skeleton";
import { type HeroOpen, InfoNote, Menu, MenuNote, menuStyles } from "../../components/Menu";
import { formatMoney, withCurrency } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { RegisterList } from "../../components/entries/RegisterList";
import { TransactionSheet } from "../../components/entries/TransactionSheet";
import { UpcomingCard } from "../../components/entries/UpcomingCard";
import { useOpenEntry } from "../../components/entries/useOpenEntry";
import { AccountRows } from "./AccountRows";
import look from "../../components/Page.module.css";
import { CardBill } from "./CardBill";
import { AccountMonth } from "./AccountMonth";
import { CardCycle } from "./CardCycle";
import { type AccountView, useAccount, useAccountAction } from "./queries";
import { useTabTitle } from "../../hooks/title";
import { useGoBack } from "../../hooks/trail";
import { useToday } from "../../hooks/session";
import { cycleLabel, CyclePill } from "../../components/CyclePill";
import { MonthPill } from "../../components/MonthPill";
import { billBars, monthBars, PeriodBars } from "../../components/PeriodBars";
import { PeriodLine } from "../../components/PeriodLine";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** 05 Nov 2026, as the page writes the day an account was closed. */
function longDay(iso: string): string {
  const [year = "", month = "1", day = ""] = iso.split("-");
  return `${day} ${MONTHS[Number(month) - 1] ?? ""} ${year}`;
}

function AccountMenu({
  view,
  open,
  onToggle,
  onError,
}: {
  view: AccountView;
  open: boolean;
  onToggle: (open: boolean) => void;
  onError: (message: string | null) => void;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const toast = useToast();
  const goBack = useGoBack();
  const act = useAccountAction();
  const many = view.has_children;
  const it = many ? "them" : "it";
  return (
    <Menu open={open} onToggle={onToggle}>
      <Link to={`/accounts/${view.id}/edit`}>
        <Icon name="edit" />
        Edit
      </Link>
      {view.closed_on ? (
        <>
          <MenuNote>
            Reopen {view.name}
            {many ? " and everything inside it" : ""} to use {it} again.
          </MenuNote>
          <button
            type="button"
            onClick={() => {
              onError(null);
              act.mutate(
                { id: view.id, action: "reopen" },
                {
                  onSuccess: () => {
                    toast("Account reopened");
                    onToggle(false);
                  },
                  onError: (e) => {
                    onError(messageOf(e));
                  },
                },
              );
            }}
          >
            Reopen account
          </button>
        </>
      ) : (
        <>
          <MenuNote>
            Done with {view.name}? Closing {many ? "it and everything inside it" : "it"} removes {it} from your lists
            and pickers. The history stays, and you can reopen {it} any time.
            {!sameAmount(view.balance, "0") &&
              ` It has to be empty first: it still holds ${withCurrency(formatMoney(view.balance, grouping), code)}.`}
          </MenuNote>
          <button
            type="button"
            className={menuStyles.danger}
            onClick={() => {
              if (!window.confirm(`Close ${view.name}? You can reopen it later.`)) return;
              onError(null);
              act.mutate(
                { id: view.id, action: "close" },
                {
                  onSuccess: () => {
                    toast("Account closed");
                    goBack("/accounts");
                  },
                  onError: (e) => {
                    onToggle(false);
                    onError(messageOf(e));
                  },
                },
              );
            }}
          >
            Close account
          </button>
        </>
      )}
    </Menu>
  );
}

export function AccountPage() {
  const { accountId = "" } = useParams();
  const grouping = useGrouping();
  const today = useToday();
  const code = useCurrency();
  const [params, setParams] = useSearchParams();
  const pages = useAccount(accountId, { cycle: params.get("cycle") ?? "", month: params.get("month") ?? "" });
  const [heroOpen, setHeroOpen] = useState<HeroOpen>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  useNewEntryHere(pages.data?.pages[0]?.new_transaction_url ?? null);
  useTabTitle(pages.data?.pages[0]?.name);

  if (pages.isError)
    return (
      <LoadError
        error={pages.error}
        onRetry={() => void pages.refetch()}
        gone={{ what: "account", to: "/accounts", list: "Accounts" }}
      />
    );
  const loaded = pages.data?.pages ?? [];
  const view = loaded[0];
  if (!view)
    return (
      <>
        <h1 className="sr-only">Account</h1>
        <Skeleton />
      </>
    );
  const entries = loaded.flatMap((p) => p.entries);
  const thisMonth = today.slice(0, 7);
  const { month, cycle } = view;
  const byPeriod = month !== null || cycle !== null;
  // Never had an entry: no month to choose and no ₹0 card, only what will show here (2026-12-27).
  const unused = byPeriod && entries.length === 0 && view.nearest == null && view.upcoming.length === 0;
  const near = view.nearest ?? null;
  const cycleThere = near === null ? undefined : cycle?.cycles.find((c) => c.start <= near && near <= c.end);
  const pickMonth = (chosen: string) => {
    // This month's address drops the month.
    setParams(chosen === thisMonth ? {} : { month: chosen });
  };
  const pickCycle = (picked: { end: string; current: boolean }) => {
    setParams(picked.current ? {} : { cycle: picked.end });
  };
  const toggle = (which: "menu" | "info") => (open: boolean) => {
    setHeroOpen(open ? which : null);
  };

  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/accounts">
          <Icon name="back" />
          Accounts
        </BackLink>
      </InBar>
      {view.can_edit && (
        <InBarActions>
          <AccountMenu view={view} open={heroOpen === "menu"} onToggle={toggle("menu")} onError={setError} />
        </InBarActions>
      )}
      <header className={byPeriod ? `${look.accountHero} ${look.toDays}` : look.accountHero}>
        <div className={view.icon && !byPeriod ? `${look.title} ${look.withTile}` : look.title}>
          {view.icon && !byPeriod && <CategoryIconTile name={view.icon} />}
          <div className={look.names}>
            <div className={look.nameRow}>
              <h1>
                {view.name}
                {view.badge && <span className={look.badge}>{view.badge}</span>}
              </h1>
              {view.details && (
                <InfoNote
                  open={heroOpen === "info"}
                  onToggle={toggle("info")}
                  label={`About ${view.name}`}
                  text={view.details}
                />
              )}
            </div>
            {!byPeriod && <p className={look.sub}>{view.sub}</p>}
          </div>
        </div>
        {month && !unused && (
          <PeriodLine count={view.total} noun="transaction">
            <MonthPill month={month.month} max={thisMonth} onChange={pickMonth} />
          </PeriodLine>
        )}
        {cycle && !unused && (
          <PeriodLine count={view.total} noun="transaction">
            <CyclePill end={cycle.end} label={cycleLabel(cycle, today)} cycles={cycle.cycles} onPick={pickCycle} />
          </PeriodLine>
        )}
        {view.closed_on && (
          <p className={look.muted}>
            Closed on {longDay(view.closed_on)}. Its history stays; nothing can be added to it until you reopen it.
          </p>
        )}
        {unused ? null : month ? (
          <AccountMonth month={month}>
            {month.current && <CardBill view={view} />}
            <PeriodBars
              bars={monthBars(view.months)}
              selected={month.month}
              onPick={pickMonth}
              owed={month.owed}
              inCard
            />
          </AccountMonth>
        ) : cycle ? (
          <CardCycle view={view} cycle={cycle}>
            <PeriodBars
              bars={billBars(cycle.cycles)}
              selected={cycle.end}
              onPick={(end) => {
                const picked = cycle.cycles.find((c) => c.end === end);
                if (picked) pickCycle(picked);
              }}
              inCard
            />
          </CardCycle>
        ) : (
          <div className={look.heroCard}>
            <p className={look.heroBalance}>
              <Figure value={view.balance} />
            </p>
            {view.balance_after !== null && view.upcoming.length > 0 && (
              <p className={look.balanceAfter}>
                {withCurrency(formatMoney(view.balance_after, grouping), code)} after the {view.upcoming.length} coming
                up
              </p>
            )}
            {view.direct !== null && !sameAmount(view.direct, "0") && (
              <p className={look.muted}>
                {formatMoney(view.direct, grouping)} posted directly to {view.name}; the rest is in its sub-accounts.
              </p>
            )}
            <CardBill view={view} />
          </div>
        )}
        {error && (
          <p className={look.error} role="alert">
            {error}
          </p>
        )}
      </header>

      {view.is_group && (
        <>
          <div className={look.sectionHead}>
            <h2>Accounts</h2>
          </div>
          <AccountRows cards={view.cards} />
        </>
      )}
      {!byPeriod && (
        <div className={look.sectionHead}>
          <h2>Transactions</h2>
        </div>
      )}
      {view.upcoming.length > 0 && (
        <UpcomingCard items={view.upcoming} total={view.upcoming_total} open={false} onOpen={openEntry} />
      )}
      {entries.length > 0 ? (
        <>
          <RegisterList rows={entries} onOpen={openEntry} />
          <LoadsMore list={pages} />
        </>
      ) : near !== null && cycle ? (
        <EmptyPeriod
          title={cycle.current ? "Nothing in this cycle yet" : "Nothing in this cycle"}
          nearest={near}
          start={cycle.start}
          current={cycle.current}
          there={cycleThere ? { name: cycleLabel(cycleThere, today), to: `?cycle=${cycleThere.end}` } : null}
          under
        />
      ) : near !== null && month ? (
        <EmptyMonth month={month.month} nearest={near} address={(m) => `?month=${m}`} under />
      ) : byPeriod ? (
        <EmptyState
          icon={view.icon ? { category: view.icon } : "list"}
          title="No transactions yet"
          compact={!unused}
          action={
            view.new_transaction_url && <EmptyAction to={view.new_transaction_url}>Record a transaction</EmptyAction>
          }
        >
          Money in and out of {view.name} shows here, with the balance after each transaction.
        </EmptyState>
      ) : (
        <div className={look.empty}>
          <p>No transactions yet.</p>
          {view.new_transaction_url && (
            <Link className={look.button} to={view.new_transaction_url}>
              Record a transaction
            </Link>
          )}
        </div>
      )}
      {openId && <TransactionSheet id={openId} onClose={closeEntry} onOpen={openEntry} />}
    </>
  );
}
