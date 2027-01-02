// The Transactions page: one month, newest first; the line that says how many and, filtered, what
// they come to; the Filter sheet; what is dated ahead in its own card; the rest of the month loads as the page scrolls. The
// month, the filters and an open entry live in the address.
import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router";

import { useGrouping } from "../../hooks/currency";
import { useNewEntryHere } from "../../hooks/newEntry";
import { useToday } from "../../hooks/session";
import { EmptyMonth as QuietMonth } from "../../components/EmptyPeriod";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { LoadError } from "../../components/LoadError";
import { LoadsMore } from "../../components/LoadsMore";
import { Skeleton } from "../../components/Skeleton";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { longDate, monthLabel, monthName } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { monthBars, PeriodBars } from "../../components/PeriodBars";
import { type Chosen, FilterSheet, type FilterKey } from "./FilterSheet";
import { type ListFilters, useTransactionsPages } from "./queries";
import { TransactionList } from "../../components/entries/TransactionList";
import styles from "./TransactionsPage.module.css";
import { TransactionSheet } from "../../components/entries/TransactionSheet";
import { UpcomingCard } from "../../components/entries/UpcomingCard";
import { useOpenEntry } from "../../components/entries/useOpenEntry";

const KEYS = ["account", "category", "merchant", "tag", "q", "kind"] as const;
function filtersOf(params: URLSearchParams, thisMonth: string): ListFilters & { month: string } {
  const filters: ListFilters & { month: string } = { month: params.get("month") ?? thisMonth };
  for (const key of KEYS) {
    const value = params.get(key);
    if (value) filters[key] = value;
  }
  return filters;
}

/** A month with nothing in it: which one, and where there is something (never "no transactions yet" when there are). */
function EmptyMonth({
  month,
  nearest,
  goTo,
}: {
  month: string;
  nearest: string | null;
  goTo: (month: string) => string;
}) {
  const today = useToday();
  const thisMonth = today.slice(0, 7);
  if (nearest === null)
    return (
      <EmptyState
        icon="list"
        title="No transactions yet"
        action={<EmptyAction to="/transactions/new">Record a transaction</EmptyAction>}
      >
        What you spend, earn and move between accounts shows here.
      </EmptyState>
    );
  const there = nearest.slice(0, 7);
  const day = longDate(nearest, today);
  return (
    <EmptyState
      icon="calendar"
      title={`Nothing in ${monthLabel(month, thisMonth)}`}
      action={
        <EmptyAction to={goTo(there)} quiet>
          Go to {monthLabel(there, thisMonth)}
        </EmptyAction>
      }
    >
      {there > month
        ? `Your first transaction was on ${day}.`
        : month === thisMonth
          ? `Your last transaction was on ${day}.`
          : `The last one before it was on ${day}.`}
    </EmptyState>
  );
}

/** Nothing matches: the filter by its name when there is one, and the way to take it off. */
function NoMatch({
  names,
  month,
  anywhere,
  clear,
}: {
  names: string[];
  month: string;
  /** Another month has some. */
  anywhere: boolean;
  clear: string;
}) {
  const thisMonth = useToday().slice(0, 7);
  const [only] = names;
  const many = names.length > 1;
  const off = `take the ${many ? "filters" : "filter"} off`;
  return (
    <EmptyState
      icon="search"
      title={`${only !== undefined && !many ? `No ${only}` : "Nothing matches"} in ${monthLabel(month, thisMonth)}`}
      action={
        <EmptyAction to={clear} quiet>
          {many ? "Clear filters" : "Clear filter"}
        </EmptyAction>
      }
    >
      {anywhere ? `Choose another month, or ${off}.` : `Nothing matches in any month: ${off} to see the rest.`}
    </EmptyState>
  );
}

export function TransactionsPage() {
  const today = useToday();
  const thisMonth = today.slice(0, 7);
  const grouping = useGrouping();
  const [params, setParams] = useSearchParams();
  const filters = filtersOf(params, thisMonth);
  const list = useTransactionsPages(filters);
  const [openId, openEntry, closeEntry] = useOpenEntry();
  const [filtering, setFiltering] = useState(false);

  const pages = list.data?.pages ?? [];
  const first = pages[0];
  const rows = pages.flatMap((p) => p.rows);
  const days = pages.flatMap((p) => p.days);
  const searching = Boolean(
    filters.q ?? filters.kind ?? filters.account ?? filters.category ?? filters.merchant ?? filters.tag,
  );
  const month = first?.month ?? filters.month;

  /** This page's address with some filters changed (an empty value drops it). */
  function addressWith(changes: Partial<Record<(typeof KEYS)[number] | "month", string>>): string {
    const next = new URLSearchParams();
    next.set("month", month);
    for (const key of KEYS) {
      const value = key in changes ? changes[key] : filters[key];
      if (value) next.set(key, value);
    }
    if (changes.month) next.set("month", changes.month);
    return `/transactions?${next.toString()}`;
  }

  const goTo = (chosen: string) => {
    setParams(new URLSearchParams(addressWith({ month: chosen }).split("?")[1]));
  };

  const applied = first?.applied ?? [];
  const found = first?.summary?.count ?? first?.total;
  // A tag's list (what Tags opens) is a page of its own: its quiet month says where the tag was used, as a category's does.
  const [only] = applied;
  const tag = applied.length === 1 && only?.key === "tag" ? only.name : undefined;
  const here = useLocation().search;
  useNewEntryHere(
    tag === undefined
      ? null
      : `/transactions/new?${new URLSearchParams({ tag, back: `/transactions${here}` }).toString()}`,
  );
  const chosen: Chosen = Object.fromEntries(applied.map((a) => [a.key, { value: filters[a.key] ?? "", name: a.name }]));

  return (
    <>
      <InBar>
        <h1>Transactions</h1>
      </InBar>
      {list.isError && !first && <LoadError error={list.error} onRetry={() => void list.refetch()} />}
      {!first && !list.isError && <Skeleton hero={false} rows={8} />}
      {first?.error && (
        <p className={styles.error} role="alert">
          {first.error}
        </p>
      )}

      <div className={styles.filterbar}>
        <span className={styles.summary} data-testid="summary">
          <b>{monthLabel(month, thisMonth)}</b>
          {found !== undefined && found > 0 && ` · ${String(found)} transaction${found === 1 ? "" : "s"}`}
          {first?.summary &&
            found !== 0 &&
            first.summary.total !== null &&
            ` · ${formatMoney(first.summary.total, grouping)} ${first.summary.word}`}
        </span>
        <button
          type="button"
          className={styles.filterOpen}
          onClick={() => {
            setFiltering(true);
          }}
        >
          <Icon name="filter" />
          {applied.length ? `Filter · ${String(applied.length)}` : "Filter"}
        </button>
      </div>
      {applied.length > 0 && (
        <p className={styles.applied}>
          {applied.map((a) => (
            <Link
              key={a.key}
              to={addressWith({ [a.key]: "" })}
              aria-label={`Remove the ${a.label.toLowerCase()} filter`}
            >
              <b>{a.name}</b> <span aria-hidden="true">✕</span>
            </Link>
          ))}
        </p>
      )}

      <PeriodBars bars={monthBars(first?.months)} selected={month} onPick={goTo} />

      {first && first.upcoming.length > 0 && (
        <UpcomingCard
          items={first.upcoming}
          total={first.upcoming_total}
          open={searching && rows.length === 0}
          onOpen={openEntry}
        />
      )}

      {rows.length > 0 ? (
        <>
          <TransactionList rows={rows} days={days} onOpen={openEntry} />
          {list.hasNextPage ? (
            <LoadsMore list={list} />
          ) : (
            pages.length > 1 && (
              <p className={styles.end}>
                That is all of {monthName(month)} · {first?.total} transactions
              </p>
            )
          )}
        </>
      ) : (
        first?.upcoming.length === 0 &&
        !first.error &&
        (tag !== undefined && first.nearest ? (
          <QuietMonth month={month} nearest={first.nearest} of={tag} address={(m) => addressWith({ month: m })} />
        ) : searching ? (
          <NoMatch
            names={applied.map((a) => a.name)}
            month={month}
            anywhere={first.months.length > 0}
            clear={`/transactions?month=${month}`}
          />
        ) : (
          <EmptyMonth month={month} nearest={first.nearest ?? null} goTo={(m) => addressWith({ month: m })} />
        ))
      )}

      {filtering && (
        <FilterSheet
          open
          start={chosen}
          filters={filters}
          onClose={() => {
            setFiltering(false);
          }}
          onClear={() => {
            setFiltering(false);
            setParams(new URLSearchParams({ month }));
          }}
          onApply={(picked) => {
            setFiltering(false);
            const changes: Partial<Record<FilterKey, string>> = {};
            for (const key of ["account", "category", "merchant", "tag"] as const)
              changes[key] = picked[key]?.value ?? "";
            setParams(new URLSearchParams(addressWith(changes).split("?")[1]));
          }}
        />
      )}
      {openId && <TransactionSheet key={openId} id={openId} onClose={closeEntry} onOpen={openEntry} />}
    </>
  );
}
