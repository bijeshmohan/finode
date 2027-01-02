// Everything about one entry, in the cards of related rows that it is recorded in (2027-01-02, project files
// transaction-page/cards/): its first line (the kind's mark, the payee over the day and the figure) with who shares it
// (Split); the accounts and the category; the envelopes; the note; the tags; a related entry. A card shows only when it
// has something to say, a row an amount only where it is not simply the whole.
// Category and Envelope open their split editor when tapped; what is missing there says so and offers Choose.
import type { ReactNode } from "react";
import { Link } from "react-router";

import type { components } from "../../api/schema";
import { useSignedMoney } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { CategoryIcon, IconTile, iconTint } from "../CategoryIcon";
import { Figure } from "../Figure";
import { Icon } from "../Icon";
import { type EntryKind, KIND_NAMES, KindDot } from "../KindDot";
import { SignedAmount } from "../SignedAmount";
import { dateChip, shortDate } from "../../lib/dates";
import type { Sign } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import type { Splitting } from "./SplitPanel";
import type { Details, Row } from "./queries";
import styles from "./Slip.module.css";

type Line = Details["from_lines"][number];
type Contact = components["schemas"]["SharedWithRead"]["contacts"][number];

const SIGNS: Record<string, Sign> = { income: "+" };
/** The icon of the system account behind opening balances: it has no page of its own to open. */
const OPENING = "flag";
/** From this many rows the slip draws them closer together, so a long entry still fits a phone. */
const LONG = 13;

const size = (amount: string) => (amount.startsWith("-") ? amount.slice(1) : amount);

/** One line of a group, before it is drawn. */
interface Item {
  key: string;
  icon: ReactNode;
  name: string;
  sub?: string | undefined;
  /** Shown when the group has several lines, or this one is not the entry's whole amount. */
  amount: string;
  sign?: Sign;
  to?: string | undefined;
  onClick?: (() => void) | undefined;
  /** Nothing chosen yet: a dashed tile, and Choose in the name's place where it can be chosen here. */
  missing?: boolean;
}

function tile(icon: string, tint?: string | null): ReactNode {
  return (
    <IconTile tint={tint ?? iconTint(icon)}>
      <CategoryIcon name={icon} size={20} />
    </IconTile>
  );
}

/** Every envelope has the same one: which envelope it is, its name says (envelopes have no icons of their own). */
function envelopeTile(dashed = false): ReactNode {
  return (
    <IconTile dashed={dashed} tint="slate">
      <Icon name="mail" />
    </IconTile>
  );
}

/** A person's icon in a tile, an account's bare: blue inside the budget, grey outside it. */
function lineIcon(line: Line): ReactNode {
  if (line.contact_id || !line.icon) return tile(line.icon ?? "user");
  return (
    <span className={`${styles.account} ${line.in_budget ? styles.inBudget : ""}`.trim()}>
      <CategoryIcon name={line.icon} size={22} />
    </span>
  );
}

function accountItem(line: Line, today: string): Item {
  let to: string | undefined;
  if (line.contact_id) to = `/contacts/${line.contact_id}`;
  else if (line.account_id && line.icon !== OPENING) to = `/accounts/${line.account_id}`;
  return {
    key: `${String(line.account_id)}-${line.name}-${line.amount}`,
    icon: lineIcon(line),
    name: line.name,
    sub: line.posted_on ? `on ${shortDate(line.posted_on, today)}` : undefined,
    amount: line.amount,
    to,
  };
}

/** Where a contact's share stands: owes you / owes you ₹500 / paid 10 Nov. */
function standing(p: Contact, today: string, money: (amount: string) => string): string {
  if (positive(p.outstanding)) {
    const word = p.direction === "payable" ? "you owe them" : "owes you";
    return sameAmount(p.outstanding, p.share) ? word : `${word} ${money(p.outstanding)}`;
  }
  if (p.settled_on === null) return "nothing owed";
  const day = shortDate(p.settled_on, today);
  return p.direction === "payable" ? `you paid ${day}` : `paid ${day}`;
}

function ItemRow({ item, withAmount }: { item: Item; withAmount: boolean }) {
  const inside = (
    <>
      {item.icon}
      <span className={styles.main}>
        {item.missing && item.onClick ? (
          <span className={styles.choose}>
            Choose <span className="sr-only">{item.name}</span>
          </span>
        ) : (
          <span className={item.missing ? styles.quiet : styles.name}>{item.name}</span>
        )}
        {item.sub && <span className={styles.sub}>{item.sub}</span>}
      </span>
      {withAmount && (
        <span className={`${styles.amount} ${item.sign === "+" ? styles.income : ""}`.trim()}>
          <SignedAmount value={size(item.amount)} sign={item.sign ?? ""} />
        </span>
      )}
    </>
  );
  if (item.to)
    return (
      <Link className={styles.row} to={item.to}>
        {inside}
      </Link>
    );
  if (item.onClick)
    return (
      <button type="button" className={styles.row} onClick={item.onClick}>
        {inside}
      </button>
    );
  return <div className={styles.row}>{inside}</div>;
}

interface GroupOfRows {
  label: string;
  items: Item[];
  /** Every row says its amount, also a single one. */
  always?: boolean;
  /** A quiet line under the rows. */
  reason?: string | null | undefined;
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section className={styles.group} aria-label={label}>
      <h3 className={styles.label}>{label}</h3>
      <div className={styles.rows}>{children}</div>
    </section>
  );
}

/** A card of related rows; nothing at all when none of them has anything to say. */
function Card({ groups, whole }: { groups: GroupOfRows[]; whole: string }) {
  const said = groups.filter((group) => group.items.length > 0);
  if (said.length === 0) return null;
  return (
    <div className={styles.card}>
      {said.map(({ label, items, always = false, reason }) => (
        <Group key={label} label={label}>
          {items.map((item) => (
            <ItemRow
              key={item.key}
              item={item}
              withAmount={always || items.length > 1 || !sameAmount(size(item.amount), size(whole))}
            />
          ))}
          {reason && <p className={styles.reason}>{reason}</p>}
        </Group>
      ))}
    </div>
  );
}

interface SlipProps {
  details: Details;
  onSplit: (what: Splitting) => void;
  /** Open another entry (a related one). */
  onOpen: (id: string) => void;
  /** Edit and the "…" menu, at the right of the first line. */
  actions: ReactNode;
}

export function Slip({ details: d, onSplit, onOpen, actions }: SlipProps) {
  const today = useToday();
  const cash = useSignedMoney();
  const money = (amount: string) => cash(amount, "");
  const { row, categories: c, envelopes: e } = d;
  const month = row.date.slice(0, 7);

  // A line without an account is a category's or what waits for one: the Category group says those.
  const from = d.from_lines.filter((line) => line.account_id);
  const to = d.to_lines.filter((line) => line.account_id);
  const contacts = d.shared_with?.contacts ?? [];
  const shared = new Set(contacts.map((p) => p.contact_id));
  // On an expense the money's far side is what it was spent on, so a person there is one it was shared with.
  const far = row.kind === "expense" ? to : row.kind === "income" ? from : [];
  const alongside = far.filter((line) => line.contact_id && !shared.has(line.contact_id));
  const accounts = (lines: Line[]) =>
    lines.filter((line) => lines !== far || !line.contact_id).map((line) => accountItem(line, today));

  const category: Item[] = c.parts.map((p) => ({
    key: p.category_id,
    icon: tile(p.icon, p.tint),
    name: p.name,
    amount: p.amount,
    onClick: c.editable
      ? () => {
          onSplit("categories");
        }
      : undefined,
  }));
  if (positive(c.left))
    category.push({
      key: "left",
      icon: (
        <IconTile dashed tint="slate">
          <Icon name="tag" />
        </IconTile>
      ),
      name: c.editable ? "a category" : "None yet",
      amount: c.left,
      missing: true,
      onClick: c.editable
        ? () => {
            onSplit("categories");
          }
        : undefined,
    });

  const split = () => {
    onSplit("envelopes");
  };
  const envelope: Item[] = e.parts.map((p) => ({
    key: p.envelope_id,
    icon: envelopeTile(),
    name: p.name,
    sub: p.balance.startsWith("-") ? `${cash(size(p.balance), "")} short` : `${cash(p.balance, "")} left`,
    amount: p.amount,
    onClick: split,
  }));
  if (e.direction !== "none" && positive(e.left)) {
    // Money coming in belongs in Unallocated, and so does an opening balance going out: neither is unfinished.
    const settled = e.direction === "in" || row.is_opening;
    envelope.push({
      key: "left",
      icon: envelopeTile(!settled),
      name: settled ? "Unallocated" : "an envelope",
      amount: e.left,
      missing: !settled,
      onClick: split,
    });
  }
  if (positive(e.dues)) envelope.push({ key: "dues", icon: envelopeTile(), name: "Credit Dues", amount: e.dues });

  const related: Item[] = (d.related_to ? [d.related_to] : d.related).map((r: Row) => ({
    key: r.id,
    icon: tile(r.icon, r.tint),
    name: r.title,
    sub: shortDate(r.date, today),
    amount: r.amount,
    sign: SIGNS[r.kind] ?? "",
    onClick: () => {
      onOpen(r.id);
    },
  }));

  const sharers: Item[] = [
    ...contacts.map((p) => ({
      key: p.contact_id,
      icon: tile("user"),
      name: p.name,
      sub: standing(p, today, money),
      amount: p.share,
      to: `/contacts/${p.contact_id}`,
    })),
    ...alongside.map((line) => accountItem(line, today)),
  ];
  // An expense's and an income's own account comes first; a transfer reads From, then Into.
  const paid: GroupOfRows = { label: row.kind === "expense" ? "Account" : "From", items: accounts(from) };
  const reached: GroupOfRows = { label: row.kind === "income" ? "Account" : "Into", items: accounts(to) };
  const where: GroupOfRows[] = [
    ...(row.kind === "income" ? [reached, paid] : [paid, reached]),
    { label: "Category", items: category, reason: c.editable ? null : c.reason },
  ];
  const envelopes: GroupOfRows = { label: "Envelope", items: envelope };
  const relatives: GroupOfRows = { label: "Related", items: related, always: true };

  const rowCount =
    [...where, envelopes, relatives].reduce((n, group) => n + group.items.length, sharers.length) +
    (d.tags.length > 0 ? 1 : 0);
  const kind: EntryKind = row.kind === "expense" || row.kind === "income" ? row.kind : "transfer";

  return (
    <div className={styles.slip} data-cards="" data-long={rowCount >= LONG ? "" : undefined}>
      <div className={styles.bar}>{actions}</div>
      <div className={styles.card}>
        <div className={styles.head}>
          <div className={styles.who}>
            <KindDot kind={kind} />
            <div>
              <h2 className={styles.title} title={row.title}>
                {row.title}
              </h2>
              <p className={styles.day}>
                <span className="sr-only">{KIND_NAMES[kind]}, </span>
                {dateChip(row.date, today)}
              </p>
            </div>
          </div>
          <div className={styles.sum}>
            <p className={row.kind === "income" ? `${styles.figure} ${styles.income}` : styles.figure}>
              <Figure value={row.amount} sign={SIGNS[row.kind] ?? ""} />
            </p>
            {d.shared_with && <p className={styles.share}>Your share {cash(d.shared_with.your_share, "")}</p>}
          </div>
        </div>
        {sharers.length > 0 && (
          <Group label="Split">
            {sharers.map((item) => (
              <ItemRow key={item.key} item={item} withAmount />
            ))}
          </Group>
        )}
      </div>
      <Card groups={where} whole={row.amount} />
      <Card groups={[envelopes]} whole={row.amount} />
      {d.comment && (
        <section className={styles.card} aria-label="Note">
          <p className={styles.text}>{d.comment}</p>
        </section>
      )}
      {d.tags.length > 0 && (
        <div className={styles.card}>
          <Group label="Tags">
            <div className={styles.tags}>
              {d.tags.map((tag) => (
                <Link key={tag} to={`/transactions?month=${month}&tag=${encodeURIComponent(tag)}`}>
                  <span>{tag}</span>
                </Link>
              ))}
            </div>
          </Group>
        </div>
      )}
      <Card groups={[relatives]} whole={row.amount} />
    </div>
  );
}
