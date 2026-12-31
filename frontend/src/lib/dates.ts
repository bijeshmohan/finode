// Days in the app's words (shared/examples/format_cases.json holds the cases). Every function takes the
// day and `today` as ISO strings (today from /api/auth/session, in FINODE_TIMEZONE), never the device's clock, and
// works on the numbers so the device's time zone cannot move a day.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const;
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

interface Day {
  year: number;
  month: number;
  day: number;
}

function parse(iso: string): Day {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) throw new Error(`not a day: ${iso}`);
  return { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
}

function weekday(d: Day): string {
  /* v8 ignore next -- @preserve: a date always has one of the seven days */
  return WEEKDAYS[new Date(Date.UTC(d.year, d.month - 1, d.day)).getUTCDay()] ?? "";
}

function month(d: Day): string {
  return MONTHS[d.month - 1] ?? "";
}

function dayBefore(iso: string): string {
  const d = parse(iso);
  return new Date(Date.UTC(d.year, d.month - 1, d.day - 1)).toISOString().slice(0, 10);
}

/** Today / Yesterday / Mon, 28 Sep / 28 Sep 2025. */
export function friendlyDate(iso: string, today: string): string {
  if (iso === today) return "Today";
  if (iso === dayBefore(today)) return "Yesterday";
  const d = parse(iso);
  if (d.year === parse(today).year) return `${weekday(d)}, ${String(d.day)} ${month(d)}`;
  return `${String(d.day)} ${month(d)} ${String(d.year)}`;
}

/** 1 Nov / 1 Nov 2027: no weekday, for a line that is already full. */
export function shortDate(iso: string, today: string): string {
  const d = parse(iso);
  const text = `${String(d.day)} ${month(d)}`;
  return d.year === parse(today).year ? text : `${text} ${String(d.year)}`;
}

/** 05 Nov 2026, as a page writes the day something was closed. */
export function closedDay(iso: string): string {
  const d = parse(iso);
  return `${String(d.day).padStart(2, "0")} ${month(d)} ${String(d.year)}`;
}

/** The day on the Add screen's date chip: Today, 24 Oct / Wed, 21 Oct / 21 Oct 2025. */
export function dateChip(iso: string, today: string): string {
  const d = parse(iso);
  if (iso === today) return `Today, ${String(d.day)} ${month(d)}`;
  if (d.year === parse(today).year) return `${weekday(d)}, ${String(d.day)} ${month(d)}`;
  return `${String(d.day)} ${month(d)} ${String(d.year)}`;
}

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** October, from a `YYYY-MM` month. */
export function monthName(month: string): string {
  return MONTH_NAMES[Number(month.slice(5, 7)) - 1] ?? "";
}

/** "December", with the year only when it is not this year's: "March 2025" (the owner's choice, 2026-12-12; the same on
 * iOS and Android). */
export function monthLabel(month: string, thisMonth: string): string {
  const name = monthName(month);
  return month.slice(0, 4) === thisMonth.slice(0, 4) ? name : `${name} ${month.slice(0, 4)}`;
}

/** "On 30 Nov", before what a month that is over came to: its figure is that day's. */
export function asOf(month: string, today: string): string {
  const { year, month: number } = parse(`${month}-01`);
  const end = new Date(Date.UTC(year, number, 0)).toISOString().slice(0, 10);
  return `On ${shortDate(end, today)}`;
}

/** A card's billing cycle: "2 Nov – 1 Dec", and for the current one "16 Nov – Today" rather than a day still to come. */
export function cycleLabel(cycle: { start: string; end: string; current: boolean }, today: string): string {
  return `${shortDate(cycle.start, today)} – ${cycle.current ? "Today" : shortDate(cycle.end, today)}`;
}

/** 25 November / 25 November 2025: a day in a sentence. */
export function longDate(iso: string, today: string): string {
  const d = parse(iso);
  const text = `${String(d.day)} ${monthName(iso)}`;
  return d.year === parse(today).year ? text : `${text} ${String(d.year)}`;
}

/** 5 Jan 2026: the day with its year always, as the import and restore previews write it. */
export function fullDate(iso: string): string {
  const d = parse(iso);
  return `${String(d.day)} ${month(d)} ${String(d.year)}`;
}
