// A category's own page: its month (the month pill beside the way back), for a spending category its budget that month
// (set and moved here: a Budgets row leads here, option A of https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx), and its
// entries. Opened from Budgets it goes back there (`back`), otherwise to Categories. The menu edits, deletes or restores
// it.
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useNewEntryHere } from "../../app/newEntry";
import { useToday } from "../../app/session";
import { useToast } from "../../app/toast";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { Figure } from "../../components/Figure";
import { Icon } from "../../components/Icon";
import { InBar, InBarActions } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import { type HeroOpen, InfoNote, Menu, MenuNote, menuStyles } from "../../components/Menu";
import { MonthPill } from "../../components/MonthPill";
import look from "../../components/Page.module.css";
import { monthName } from "../../lib/dates";
import { safeNext } from "../../lib/safeNext";
import { CategoryBudget } from "../budget/CategoryBudget";
import { RegisterList } from "../transactions/RegisterList";
import { TransactionSheet } from "../transactions/TransactionSheet";
import { useOpenEntry } from "../transactions/useOpenEntry";
import { type CategoryView, useCategory, useCategoryChange } from "./queries";
import { useTabTitle } from "../../app/title";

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
  const change = useCategoryChange();
  const toast = useToast();
  const navigate = useNavigate();
  const earning = view.kind === "earning";
  return (
    <Menu open={open} onToggle={onToggle}>
      <Link to={`/categories/${view.id}/edit?back=${encodeURIComponent(`/categories/${view.id}?month=${view.month}`)}`}>
        <Icon name="edit" />
        Edit
      </Link>
      {!earning && (
        <Link to={`/envelopes/${view.id}`}>
          <Icon name="budget" />
          Open the envelope
        </Link>
      )}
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
                    toast(earning ? "Category restored" : "Envelope restored");
                    onToggle(false);
                  },
                  onError: (e) => {
                    onError(messageOf(e));
                  },
                },
              );
            }}
          >
            {earning ? "Restore category" : "Restore envelope"}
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
                    toast(earning ? "Category deleted" : "Envelope deleted");
                    void navigate(earning ? "/categories" : "/envelopes");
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
            {earning ? "Delete category" : "Delete envelope"}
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
  const [heroOpen, setHeroOpen] = useState<HeroOpen>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  const view = query.data;
  useNewEntryHere(view?.new_transaction_url ?? null);
  useTabTitle(view?.name);

  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  if (!view)
    return (
      <>
        <h1 className="sr-only">Category</h1>
        <Skeleton />
      </>
    );
  const earning = view.kind === "earning";
  const leave = back ? safeNext(back) : earning ? "/categories" : `/envelopes/${view.id}`;
  const leaveName = leave.startsWith("/envelopes/")
    ? view.name
    : leave.startsWith("/envelopes")
      ? "Envelopes"
      : "Categories";
  const toggle = (which: "menu" | "info") => (open: boolean) => {
    setHeroOpen(open ? which : null);
  };

  return (
    <>
      <InBar>
        <Link className={look.back} to={leave}>
          <Icon name="back" />
          {leaveName}
        </Link>
      </InBar>
      <InBarActions>
        <CategoryMenu view={view} open={heroOpen === "menu"} onToggle={toggle("menu")} onError={setError} />
      </InBarActions>
      <div className={look.pillRow}>
        <MonthPill
          month={view.month}
          // A budget is planned ahead, as on Budgets; what came in is never ahead.
          {...(earning ? { max: today.slice(0, 7) } : {})}
          onChange={(m) => {
            setParams(new URLSearchParams(back ? { month: m, back } : { month: m }));
          }}
        />
      </div>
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
              {view.details && (
                <InfoNote
                  open={heroOpen === "info"}
                  onToggle={toggle("info")}
                  label={`About ${view.name}`}
                  text={view.details}
                />
              )}
            </div>
            <p className={look.sub}>{earning ? "Income" : "Envelope"}</p>
          </div>
        </div>
        {view.closed_on && (
          <p className={look.muted}>
            Closed on {longDay(view.closed_on)}. Its history stays; nothing can be added to it until you restore it.
          </p>
        )}
        {view.budget ? (
          <CategoryBudget categoryId={view.id} month={view.month} budget={view.budget} />
        ) : (
          <div className={look.heroCard}>
            <span className={look.muted}>
              {earning ? "Earned" : "Spent"} in {monthName(view.month)}
            </span>
            <p className={look.heroBalance}>
              <Figure value={view.total} />
            </p>
          </div>
        )}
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
          <p>Nothing in {monthName(view.month)}.</p>
        </div>
      )}
      {openId && <TransactionSheet id={openId} onClose={closeEntry} onOpen={openEntry} />}
    </>
  );
}
