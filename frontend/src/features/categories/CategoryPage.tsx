// A category's own page: its month (the month pill beside the way back), for a spending category its budget that month
// (set and moved here: a Budgets row leads here, option A of https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx), and its
// entries. It goes back to `back`, otherwise to its kind's list on Categories, whose rows lead here. The menu edits,
// deletes or restores it: nowhere else does (the owner's choice, 2026-12-24).
import { useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useNewEntryHere } from "../../app/newEntry";
import { useToday } from "../../app/session";
import { useToast } from "../../app/toast";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { Figure } from "../../components/Figure";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { InBar, InBarActions } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { Menu, MenuNote, menuStyles } from "../../components/Menu";
import { MonthPill, monthLabel } from "../../components/MonthPill";
import look from "../../components/Page.module.css";
import { monthName } from "../../lib/dates";
import { safeNext } from "../../lib/safeNext";
import { RegisterList } from "../transactions/RegisterList";
import { TransactionSheet } from "../transactions/TransactionSheet";
import { useOpenEntry } from "../transactions/useOpenEntry";
import { type CategoryView, listOf, useCategory, useCategoryChange } from "./queries";
import { useTabTitle } from "../../app/title";
import { useGoBack } from "../../app/trail";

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
        <div className={`${look.title} ${look.withTile}`}>
          <CategoryIconTile name={view.icon} tint={view.tint} />
          <div className={look.names}>
            <div className={look.nameRow}>
              <h1>
                {view.name}
                {view.built_in && <span className={look.badge}>built in</span>}
                {view.closed_on && <span className={look.badge}>closed</span>}
              </h1>
            </div>
            <p className={look.sub}>{earning ? "Income category" : "Expense category"}</p>
          </div>
        </div>
        {view.closed_on && (
          <p className={look.muted}>
            Closed on {longDay(view.closed_on)}. Its history stays; nothing can be added to it until you restore it.
          </p>
        )}
        <div className={look.heroCard}>
          <div className={look.heroTop}>
            <span>
              {earning ? "Earned" : "Spent"} in {monthName(view.month)}
            </span>
            <MonthPill
              month={view.month}
              // What was spent or earned is never ahead.
              max={today.slice(0, 7)}
              onChange={(m) => {
                setParams(new URLSearchParams(back ? { month: m, back } : { month: m }));
              }}
            />
          </div>
          <p className={look.heroBalance}>
            <Figure value={view.total} />
          </p>
        </div>
        {error && (
          <p className={look.error} role="alert">
            {error}
          </p>
        )}
      </header>

      <div className={look.sectionHead}>
        <h2>Transactions</h2>
      </div>
      {view.entries.length > 0 ? (
        <RegisterList rows={view.entries} onOpen={openEntry} />
      ) : (
        <div className={look.empty}>
          <p>Nothing in {monthLabel(view.month, today.slice(0, 7))}.</p>
        </div>
      )}
      {openId && <TransactionSheet id={openId} onClose={closeEntry} onOpen={openEntry} />}
    </>
  );
}
