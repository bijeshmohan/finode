// Who shares a bill you paid, and how (2026-12-22): a sheet over the Add screen. You are always in it; tick the others.
// It says only that: what the bill was paid from is the page's own "From", and what your share was for its
// Category and Envelope. Every figure is the server's (the share preview). Done keeps it, closing leaves it as it was.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useSignedMoney } from "../../hooks/currency";
import lines from "../../components/lines/Lines.module.css";
import { Sheet } from "../../components/Sheet";
import { positive } from "../../lib/split";
import { type EntryFormView, type SharePreviewAsk, useSharePreview } from "./queries";
import { expenseBody, type ExpenseShareState, type Method } from "./share";
import { NoContacts } from "./ShareEditor";
import styles from "./SplitSheet.module.css";
import parts from "./ShareEditor.module.css";

const METHODS: [Method, string][] = [
  ["equal", "Equally"],
  ["exact", "Amounts"],
  ["percentage", "%"],
  ["shares", "Shares"],
];

/** "Asha", "Asha and Ravi", "Asha, Ravi and Meera". */
function namesOf(names: string[]): string {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.slice(-1).join("")}`;
}

/** What the server is asked while the bill has an amount and someone to share it with. */
export function askOf(total: string, share: ExpenseShareState): SharePreviewAsk | null {
  return positive(total) && share.contacts.length > 0 ? { total, payee: "", share: expenseBody(share) } : null;
}

interface SplitSheetProps {
  share: ExpenseShareState;
  contacts: EntryFormView["contacts"];
  /** The bill, as plain digits; empty while none is typed. */
  total: string;
  onDone: (share: ExpenseShareState) => void;
  onClose: () => void;
}

export function SplitSheet({ share: start, contacts, total, onDone, onClose }: SplitSheetProps) {
  const cash = useSignedMoney();
  const [share, setShare] = useState(start);
  const ask = askOf(total, share);
  const preview = useSharePreview(ask);
  const money = (value: string) => cash(value, "");
  // A figure is shown only for the contacts it was worked out for.
  const bill = ask !== null && !preview.isError ? preview.data?.expense : undefined;
  const partOf = (contactId: string | null) =>
    bill?.shares.find((s) => (contactId === null ? s.is_self : s.contact_id === contactId))?.share_amount;
  const valued = share.method !== "equal";
  const names = contacts.filter((p) => share.contacts.some((q) => q.contactId === p.id)).map((p) => p.name);

  const toggle = (id: string) => {
    setShare((now) => ({
      ...now,
      contacts: now.contacts.some((p) => p.contactId === id)
        ? now.contacts.filter((p) => p.contactId !== id)
        : [...now.contacts, { contactId: id, value: "" }],
    }));
  };

  /** A person's figure at the end of their row: the box their share is typed in, or what it comes to. */
  const figure = (contactId: string | null, label: string, value: string, onChange: (value: string) => void) => {
    const part = partOf(contactId);
    return (
      <>
        {valued && share.method !== "exact" && part && <span className={styles.part}>{money(part)}</span>}
        {valued ? (
          <input
            className={parts.value}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            aria-label={label}
            value={value}
            onChange={(event) => {
              onChange(event.target.value);
            }}
          />
        ) : (
          part && <span className={styles.amount}>{money(part)}</span>
        )}
      </>
    );
  };

  return (
    <Sheet open onClose={onClose} title={positive(total) ? `Split ${money(total)}` : "Split"}>
      {contacts.length === 0 ? (
        <NoContacts what="costs" />
      ) : (
        <div className={styles.sheet}>
          <fieldset className={parts.plain}>
            <legend className="sr-only">How it is split</legend>
            <div className={parts.seg}>
              {METHODS.map(([key, name]) => (
                <label key={key}>
                  <input
                    type="radio"
                    name="split_method"
                    checked={share.method === key}
                    onChange={() => {
                      // What was typed means something else now (₹300 is not 300%).
                      setShare((now) => ({
                        ...now,
                        method: key,
                        selfValue: "",
                        contacts: now.contacts.map((p) => ({ ...p, value: "" })),
                      }));
                    }}
                  />
                  <span>{name}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <ul className={styles.contacts}>
            <li className={styles.contact}>
              <span className={styles.you}>
                <span className={`${styles.tick} ${styles.always}`} aria-hidden="true" />
                You
              </span>
              {figure(null, "Your share value", share.selfValue, (selfValue) => {
                setShare((now) => ({ ...now, selfValue }));
              })}
            </li>
            {contacts.map((p) => {
              const mine = share.contacts.find((q) => q.contactId === p.id);
              return (
                <li key={p.id} className={styles.contact}>
                  <button
                    type="button"
                    className={styles.pick}
                    aria-pressed={mine !== undefined}
                    onClick={() => {
                      toggle(p.id);
                    }}
                  >
                    <span className={styles.tick} aria-hidden="true" />
                    {p.name}
                  </button>
                  {mine &&
                    figure(p.id, `${p.name}'s share value`, mine.value, (value) => {
                      setShare((now) => ({
                        ...now,
                        contacts: now.contacts.map((q) => (q.contactId === p.id ? { ...q, value } : q)),
                      }));
                    })}
                </li>
              );
            })}
          </ul>
          <div className={styles.result} aria-live="polite">
            {bill && (
              <>
                <p>
                  <span>Your share</span>
                  <b>{money(bill.user_share)}</b>
                </p>
                <p>
                  <span>{`${namesOf(names)} ${names.length === 1 ? "owes" : "owe"} you`}</span>
                  <b>{money(bill.others_owe)}</b>
                </p>
              </>
            )}
            {ask !== null && preview.isError && <p>{messageOf(preview.error)}</p>}
          </div>
          <button
            type="button"
            className={parts.done}
            onClick={() => {
              onDone(share);
            }}
          >
            {share.contacts.length === 0 && start.contacts.length > 0 ? "Don't split" : "Done"}
          </button>
        </div>
      )}
    </Sheet>
  );
}

/** Who shares the entry, in the Add screen's card, right after its account and before what it was for, since that is
 * said of one's own share only (the owner's choice, 2026-12-25). "Just me" until contacts are chosen; then each with what
 * they owe, and one's own share. A tap opens the sheet to change it. */
export function SplitPart({
  share,
  opens,
  contacts,
  total,
  preview,
  onOpen,
}: {
  /** null: nobody shares it. */
  share: ExpenseShareState | null;
  /** Whether a tap opens a sheet (an income asks on the page). */
  opens: boolean;
  contacts: EntryFormView["contacts"];
  total: string;
  /** The page's own: asked once, or a second asking would take the answer off the page again for a moment. */
  preview: ReturnType<typeof useSharePreview>;
  onOpen: () => void;
}) {
  const cash = useSignedMoney();
  const ask = share && askOf(total, share);
  const theirs = contacts.filter((p) => share?.contacts.some((q) => q.contactId === p.id));
  const bill = ask !== null && !preview.isError ? preview.data?.expense : undefined;
  const says = bill
    ? `${theirs.length === 1 ? "owes" : "owe"} ${cash(bill.others_owe, "")}`
    : ask !== null && preview.isError
      ? messageOf(preview.error)
      : "";
  return (
    <section className={lines.group} aria-labelledby="split-with">
      <h2 id="split-with" className={lines.label}>
        Split
      </h2>
      <div className={theirs.length > 1 ? `${lines.rows} ${lines.several}` : lines.rows}>
        {theirs.length === 0 && (
          <div className={lines.row} data-open="">
            <button
              type="button"
              className={lines.pick}
              aria-haspopup={opens ? "dialog" : undefined}
              aria-label="Split: just me"
              onClick={onOpen}
            >
              <span className={lines.name}>Just me</span>
            </button>
          </div>
        )}
        {theirs.map((p, index) => {
          const part = bill?.shares.find((s) => s.contact_id === p.id)?.share_amount;
          return (
            <div key={p.id} className={lines.row}>
              <button
                type="button"
                className={lines.pick}
                aria-haspopup="dialog"
                aria-label={index === 0 ? `Split with ${namesOf(theirs.map((q) => q.name))} ${says}`.trim() : p.name}
                onClick={onOpen}
              >
                <span className={lines.name}>{p.name}</span>
              </button>
              {part && (
                <span className={lines.rowAmount}>
                  <span className={lines.figure}>{cash(part, "")}</span>
                </span>
              )}
            </div>
          );
        })}
        {bill && <p className={lines.scaled}>{`Your share ${cash(bill.user_share, "")}`}</p>}
        {ask !== null && preview.isError && (
          <p className={lines.over} aria-live="polite">
            {says}
          </p>
        )}
      </div>
    </section>
  );
}
