// A category's own page, like a tag's list (the owner's choice, 2026-12-25): its name, a line with its month and what it
// came to, and that month's entries; no card. It goes back to `back`, otherwise to its kind's list on Categories, whose rows lead here. The menu edits,
// deletes or restores it: nowhere else does (the owner's choice, 2026-12-24).
import { useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useGrouping } from "../../hooks/currency";
import { useNewEntryHere } from "../../hooks/newEntry";
import { useToday } from "../../hooks/session";
import { useToast } from "../../hooks/toast";
import { BackLink } from "../../components/BackLink";
import { EmptyMonth } from "../../components/EmptyPeriod";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Icon } from "../../components/Icon";
import { InBar, InBarActions } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { Menu, MenuNote, menuStyles } from "../../components/Menu";
import { MonthPill } from "../../components/MonthPill";
import { monthBars, PeriodBars } from "../../components/PeriodBars";
import { PeriodLine } from "../../components/PeriodLine";
import look from "../../components/Page.module.css";
import { formatMoney } from "../../lib/money";
import { safeNext } from "../../lib/safeNext";
import { RegisterList } from "../../components/entries/RegisterList";
import { TransactionSheet } from "../../components/entries/TransactionSheet";
import { useOpenEntry } from "../../components/entries/useOpenEntry";
import { type CategoryView, listOf, useCategory, useCategoryChange } from "./queries";
import { useTabTitle } from "../../hooks/title";
import { useGoBack } from "../../hooks/trail";

const SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function longDay(iso: string): string {
  const [year = "", month = "1", day = ""] = iso.split("-");
  return `${day} ${SHORT[Number(month) - 1] ?? ""} ${year}`;
}

function CategoryMenu({
  view,
  open,
  onToggle,
  onError,
}: {
  view: CategoryView;
  open: boolean;
  onToggle: (open: boolean) => void;
  onError: (message: string | null) => void;
}) {
  const location = useLocation();
  const change = useCategoryChange();
  const toast = useToast();
  const goBack = useGoBack();
  return (
    <Menu open={open} onToggle={onToggle}>
      <Link to={`/categories/${view.id}/edit?back=${encodeURIComponent(location.pathname + location.search)}`}>
        <Icon name="edit" />
        Edit
      </Link>
      {view.closed_on ? (
        <>
          <MenuNote>
            {view.name} was deleted: it is out of your lists and pickers, and its history stays in the reports.
          </MenuNote>
          <button
            type="button"
            onClick={() => {
              onError(null);
              change.mutate(
                { action: "reopen", id: view.id },
                {
                  onSuccess: () => {
                    toast("Category restored");
                    onToggle(false);
                  },
                  onError: (e) => {
                    onError(messageOf(e));
                  },
                },
              );
            }}
          >
            Restore category
          </button>
        </>
      ) : (
        !view.built_in && (
          <button
            type="button"
            className={menuStyles.danger}
            onClick={() => {
              const ask =
                `Delete ${view.name}? If there are entries, they stay in your history and reports, but it leaves ` +
                "your lists and pickers.";
              if (!window.confirm(ask)) return;
              onError(null);
              change.mutate(
                { action: "delete", id: view.id },
                {
                  onSuccess: () => {
                    toast("Category deleted");
                    goBack(listOf(view.kind));
                  },
                  onError: (e) => {
                    onToggle(false);
                    onError(messageOf(e));
                  },
                },
              );
            }}
          >
            <Icon name="trash" />
            Delete category
          </button>
        )
      )}
    </Menu>
  );
}

export function CategoryPage() {
  const { categoryId = "" } = useParams();
  const today = useToday();
  const grouping = useGrouping();
  const [params, setParams] = useSearchParams();
  const asked = params.get("month");
  const back = params.get("back");
  const query = useCategory(categoryId, asked);
  const [menuOpen, setMenuOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  const view = query.data;
  useNewEntryHere(view?.new_transaction_url ?? null);
  useTabTitle(view?.name);

  if (query.isError)
    return (
      <LoadError
        error={query.error}
        onRetry={() => void query.refetch()}
        gone={{ what: "category", to: "/categories", list: "Categories" }}
      />
    );
  if (!view)
    return (
      <>
        <h1 className="sr-only">Category</h1>
        <Skeleton />
      </>
    );
  const earning = view.kind === "income";
  const leave = back ? safeNext(back) : listOf(view.kind);
  // Never had an entry: no month to choose and no figure, only what will show here (2026-12-27).
  const unused = view.entries.length === 0 && view.nearest == null;
  const address = (month: string) => `?${new URLSearchParams(back ? { month, back } : { month }).toString()}`;
  const pick = (month: string) => {
    setParams(new URLSearchParams(back ? { month, back } : { month }));
  };
  const leaveName = leave.startsWith("/categories") ? "Categories" : "Back";

  return (
    <>
      <InBar>
        <BackLink className={look.back} to={leave}>
          <Icon name="back" />
          {leaveName}
        </BackLink>
      </InBar>
      <InBarActions>
        <CategoryMenu view={view} open={menuOpen} onToggle={setMenuOpen} onError={setError} />
      </InBarActions>
      <header className={look.accountHero}>
        <div className={look.title}>
          <div className={look.names}>
            <div className={look.nameRow}>
              <h1>
                {view.name}
                {view.built_in && <span className={look.badge}>built in</span>}
                {view.closed_on && <span className={look.badge}>closed</span>}
              </h1>
            </div>
          </div>
        </div>
        {!unused && (
          <PeriodLine
            count={view.entries.length}
            noun="transaction"
            more={`${formatMoney(view.total, grouping)} ${earning ? "earned" : "spent"}`}
          >
            <MonthPill
              month={view.month}
              // What was spent or earned is never ahead.
              max={today.slice(0, 7)}
              onChange={pick}
            />
          </PeriodLine>
        )}
        <PeriodBars bars={monthBars(view.months)} selected={view.month} onPick={pick} />
        {view.closed_on && (
          <p className={look.muted}>
            Closed on {longDay(view.closed_on)}. Its history stays; nothing can be added to it until you restore it.
          </p>
        )}
        {error && (
          <p className={look.error} role="alert">
            {error}
          </p>
        )}
      </header>

      {view.entries.length > 0 ? (
        <RegisterList rows={view.entries} onOpen={openEntry} />
      ) : view.nearest != null ? (
        <EmptyMonth month={view.month} nearest={view.nearest} address={address} />
      ) : (
        <EmptyState
          icon={{ category: view.icon }}
          title="No transactions yet"
          action={
            view.new_transaction_url &&
            !view.built_in && (
              <EmptyAction to={view.new_transaction_url}>Record an {earning ? "income" : "expense"}</EmptyAction>
            )
          }
        >
          {view.built_in
            ? `${earning ? "Income" : "Spending"} with no category shows here, month by month.`
            : `What you ${earning ? "earn as" : "spend on"} ${view.name} shows here, month by month.`}
        </EmptyState>
      )}
      {openId && <TransactionSheet id={openId} onClose={closeEntry} onOpen={openEntry} />}
    </>
  );
}
