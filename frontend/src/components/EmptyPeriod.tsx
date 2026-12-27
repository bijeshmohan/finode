// What an account's, a category's or an envelope's page says for a month (or a card's billing cycle) with nothing in it:
// when the nearest entry was, and the way there (the owner's choice, 2026-12-27, project files `empty-pages/`; the
// phones say the same).
import { useToday } from "../hooks/session";
import { longDate } from "../lib/dates";
import { EmptyAction, EmptyState } from "./EmptyState";
import { monthLabel } from "./MonthPill";

interface EmptyPeriodProps {
  /** "Nothing in December". */
  title: string;
  /** The nearest day that has an entry, as the server says it. */
  nearest: string;
  /** The period's first day, or its month: a nearest day after it is the first there is. */
  start: string;
  /** This month, or the cycle still running. */
  current: boolean;
  noun?: "transaction" | "entry";
  /** Whose they are, where nothing else on the page's sentence says it: a tag's name ("goa-trip"). */
  of?: string | undefined;
  /** Where the button leads ("November"), and to which address; none when there is no such place to show. */
  there: { name: string; to: string } | null;
  /** Under a card, rather than alone on the page. */
  under?: boolean;
}

export function EmptyPeriod({
  title,
  nearest,
  start,
  current,
  noun = "transaction",
  of,
  there,
  under,
}: EmptyPeriodProps) {
  const day = longDate(nearest, useToday());
  const one = of === undefined ? noun : `${of} ${noun}`;
  return (
    <EmptyState
      icon="calendar"
      title={title}
      compact={under ?? false}
      action={
        there && (
          <EmptyAction to={there.to} quiet>
            Go to {there.name}
          </EmptyAction>
        )
      }
    >
      {nearest > start
        ? `The first ${one} was on ${day}.`
        : current
          ? `The last ${one} was on ${day}.`
          : `The last one before it was on ${day}.`}
    </EmptyState>
  );
}

/** The same for a month: its name, and the month the nearest day is in. */
export function EmptyMonth({
  month,
  address,
  ...rest
}: Pick<EmptyPeriodProps, "nearest" | "noun" | "of" | "under"> & {
  month: string;
  /** The page's address for a month. */
  address: (month: string) => string;
}) {
  const thisMonth = useToday().slice(0, 7);
  const there = rest.nearest.slice(0, 7);
  return (
    <EmptyPeriod
      {...rest}
      title={`Nothing in ${monthLabel(month, thisMonth)}`}
      start={month}
      current={month === thisMonth}
      there={{ name: monthLabel(there, thisMonth), to: address(there) }}
    />
  );
}
