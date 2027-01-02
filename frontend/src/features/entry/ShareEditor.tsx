// The Split of an income on the Add screen: which part of it is theirs and who received some of it for you. Only what is
// typed for the contacts ticked is sent; the server works out the rest and its preview shows it (SharePreview). A bill you
// paid has a sheet of its own (SplitSheet).
import { type ReactNode, useState } from "react";
import { Link } from "react-router";

import { Icon } from "../../components/Icon";
import { ACCOUNT_GROUPS, labelOf } from "../../components/lines/kinds";
import { ContactsSheet } from "./ContactsSheet";
import { Picker } from "../../components/lines/Picker";
import type { PickGroup } from "../../components/lines/queries";
import type { EntryFormView } from "./queries";
import type { IncomeContact, IncomeShareState } from "./share";
import styles from "./ShareEditor.module.css";

function only(groups: PickGroup[], titles: string[]): PickGroup[] {
  return groups.filter((g) => titles.includes(g.title));
}

interface FieldPickProps {
  label: string;
  empty: string;
  value: string | null;
  groups: PickGroup[];
  clearable?: boolean;
  onChange: (id: string | null) => void;
}

/** A labelled field that opens the picker. */
function FieldPick({ label, empty, value, groups, clearable = false, onChange }: FieldPickProps) {
  const [open, setOpen] = useState(false);
  const shown = labelOf(value, groups);
  return (
    <div className={styles.under}>
      <span aria-hidden="true">{label}</span>
      <button
        type="button"
        className={shown ? styles.fieldPick : `${styles.fieldPick} ${styles.empty}`}
        aria-haspopup="dialog"
        aria-label={`${label}: ${shown ?? empty}`}
        onClick={() => {
          setOpen(true);
        }}
      >
        <span>{shown ?? empty}</span>
      </button>
      {open && (
        <Picker
          open
          title={label}
          groups={groups}
          value={value}
          {...(clearable ? { clearable: empty } : {})}
          onChange={onChange}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}

export function NoContacts({ what }: { what: string }) {
  return (
    <div className={styles.empty}>
      <p>Add the contacts you share {what} with first.</p>
      <Link className={styles.button} to="/contacts/new">
        Add a contact
      </Link>
    </div>
  );
}

function nameIn(contacts: { id: string; name: string }[], id: string): string {
  /* v8 ignore next -- @preserve: only someone in the list is chosen */
  return contacts.find((p) => p.id === id)?.name ?? "";
}

interface ContactsListProps<P extends { contactId: string }> {
  contacts: EntryFormView["contacts"];
  chosen: P[];
  make: (contactId: string) => P;
  onChange: (contacts: P[]) => void;
  children: (contact: P, name: string, set: (next: Partial<P>) => void) => ReactNode;
  before?: ReactNode;
}

/** The contacts ticked, one row each with a Remove, and "+ Add contacts" opening the sheet. */
function ContactsList<P extends { contactId: string }>({
  contacts,
  chosen,
  make,
  onChange,
  children,
  before,
}: ContactsListProps<P>) {
  const [adding, setAdding] = useState(false);
  const nameOf = (id: string) => nameIn(contacts, id);
  const toggle = (id: string) => {
    onChange(chosen.some((p) => p.contactId === id) ? chosen.filter((p) => p.contactId !== id) : [...chosen, make(id)]);
  };
  return (
    <div className={styles.tile}>
      {before}
      {chosen.map((contact) => {
        const name = nameOf(contact.contactId);
        return (
          <div key={contact.contactId} className={styles.shareRow}>
            <span className={styles.name}>{name}</span>
            {children(contact, name, (next) => {
              onChange(chosen.map((p) => (p.contactId === contact.contactId ? { ...p, ...next } : p)));
            })}
            <button
              type="button"
              className={styles.remove}
              aria-label={`Remove ${name}`}
              onClick={() => {
                toggle(contact.contactId);
              }}
            >
              <Icon name="close" />
            </button>
          </div>
        );
      })}
      <button
        type="button"
        className={styles.addContacts}
        onClick={() => {
          setAdding(true);
        }}
      >
        + Add contacts
      </button>
      {adding && (
        <ContactsSheet
          contacts={contacts}
          chosen={chosen.map((p) => p.contactId)}
          onToggle={toggle}
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </div>
  );
}

/** A disclosure that starts open when it already holds something, then is the person's to open and close. */
function Extra({ title, startOpen, children }: { title: string; startOpen: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(startOpen);
  return (
    <details
      className={styles.extra}
      open={open}
      onToggle={(event) => {
        setOpen(event.currentTarget.open);
      }}
    >
      <summary>
        <span>{title}</span>
        <Icon name="chevron-right" />
      </summary>
      <div className={styles.extraBody}>{children}</div>
    </details>
  );
}

function Value({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <input
      className={styles.value}
      type="text"
      inputMode="decimal"
      autoComplete="off"
      aria-label={label}
      value={value}
      onChange={(event) => {
        onChange(event.target.value);
      }}
    />
  );
}

interface IncomeProps {
  share: IncomeShareState;
  contacts: EntryFormView["contacts"];
  groups: PickGroup[];
  onChange: (share: IncomeShareState) => void;
}

export function IncomeShareEditor({ share, contacts, groups, onChange }: IncomeProps) {
  if (contacts.length === 0) return <NoContacts what="money" />;
  const set = (next: Partial<IncomeShareState>) => {
    onChange({ ...share, ...next });
  };
  const nameOf = (id: string) => nameIn(contacts, id);
  return (
    <div className={styles.editor}>
      <FieldPick
        label="Category"
        empty="Uncategorised"
        clearable
        value={share.categoryId}
        groups={only(groups, ["Income"])}
        onChange={(categoryId) => {
          set({ categoryId });
        }}
      />
      <FieldPick
        label="Account"
        empty="Choose…"
        value={share.accountId}
        groups={only(groups, ACCOUNT_GROUPS)}
        onChange={(accountId) => {
          set({ accountId });
        }}
      />
      <fieldset className={styles.plain}>
        <legend className={styles.legend}>
          Their part <span className={styles.muted}>(you hold it for them; only the rest is your income)</span>
        </legend>
        <ContactsList<IncomeContact>
          contacts={contacts}
          chosen={share.contacts}
          make={(contactId) => ({ contactId, theirs: "", received: "" })}
          onChange={(chosen) => {
            set({ contacts: chosen });
          }}
        >
          {(contact, name, change) => (
            <Value
              label={`${name}'s part`}
              value={contact.theirs}
              onChange={(theirs) => {
                change({ theirs });
              }}
            />
          )}
        </ContactsList>
      </fieldset>
      <Extra title="Someone else received some of it for you" startOpen={share.contacts.some((p) => p.received !== "")}>
        {share.contacts.map((p) => (
          <label key={p.contactId} className={styles.paid}>
            {nameOf(p.contactId)} received
            <input
              className={styles.value}
              type="text"
              inputMode="decimal"
              autoComplete="off"
              value={p.received}
              onChange={(event) => {
                set({
                  contacts: share.contacts.map((q) =>
                    q.contactId === p.contactId ? { ...q, received: event.target.value } : q,
                  ),
                });
              }}
            />
          </label>
        ))}
      </Extra>
    </div>
  );
}
