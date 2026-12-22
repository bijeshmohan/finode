// The Add / Edit screen: what kind of entry, the amount, where the money came from
// and went (rows on each side, chosen in our own picker, each with its own amount and posting day from its settings),
// and for a payment into a loan or fund what it was for. The server decides what the choices record
// (services/entry.py); this screen only sends them.
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { messageOf } from "../../api/messages";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { useGrouping, usePlaces } from "../../app/currency";
import { useToast } from "../../app/toast";
import { Icon } from "../../components/Icon";
import { type EntryKind, KIND_NAMES, KindSheet } from "../../components/KindSheet";
import { DateChip } from "../../components/lines/DateChip";
import { type Kind, withPerson } from "../../components/lines/kinds";
import { Lines, linesBody, type LinesState, useLines, withKindChosen } from "../../components/lines/Lines";
import { datesFrom, type RowState, startRows } from "../../components/lines/rows";
import { cleanAmount, type Grouping, groupAmount, tidyAmount } from "../../lib/amount";
import { safeNext } from "../../lib/safeNext";
import { personNote, positive } from "../../lib/split";
import { useDeleteTransaction } from "../transactions/queries";
import styles from "../../components/lines/Form.module.css";
import { PayeeField } from "../../components/lines/PayeeField";
import type { PickGroup } from "../../components/lines/queries";
import { Related } from "./RelatedPicker";
import {
  carryIncome,
  expenseBody,
  type ExpenseShareState,
  incomeBody,
  type IncomeShareState,
  startExpense,
  startIncome,
} from "./share";
import { IncomeShareEditor } from "./ShareEditor";
import styles2 from "./ShareEditor.module.css";
import { SharePreview } from "./SharePreview";
import { SplitRow, SplitSheet } from "./SplitSheet";
import bold from "./EntryPage.module.css";
import { type Key, Keypad, wantsKeypad } from "./Keypad";
import { TagRow } from "./TagRow";
import { type EntryBody, type EntryFormView, useSaveEntry } from "./queries";

const ASK = "Delete this transaction? Account balances will change. This cannot be undone.";

export interface EntryState extends LinesState {
  payee: string;
  payeePerson: { id: string; name: string } | null;
  comment: string;
  tags: string[];
  related: EntryFormView["related"];
  /** "split": an expense or an income shared with people. */
  mode: "simple" | "split";
  expenseShare: ExpenseShareState;
  incomeShare: IncomeShareState;
}

function startState(form: EntryFormView, grouping: Parameters<typeof groupAmount>[1]): EntryState {
  return {
    kind: form.kind,
    total: form.total ? groupAmount(form.total, grouping) : "",
    payee: form.payee,
    payeePerson: form.payee_person,
    date: form.date,
    credit: startRows(form.from_rows, grouping),
    debit: startRows(form.to_rows, grouping),
    comment: form.comment,
    tags: form.tags,
    related: form.related,
    mode: form.mode,
    expenseShare: startExpense(form.expense_share, grouping),
    incomeShare: startIncome(form.income_share, grouping),
    outside: form.outside,
  };
}

const shareable = (kind: Kind) => kind === "expense" || kind === "income";

/** On a computer the amount takes the focus at once; on a phone that would raise the keypad over the screen. */
function onComputer(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
}

interface ScreenProps {
  form: EntryFormView;
  /** The entry being edited. */
  transactionId?: string;
  /** Where to go after saving or deleting (inside the app only). */
  back?: string | null;
  /** The kind chosen on the + sheet, when it differs from where the form starts. */
  startKind?: EntryKind | null;
  /** Whether the category side is drawn: only when editing an entry (2026-12-15, the owner's choice: a new entry is
   * recorded without one and filed later from Budgets). */
  categories?: boolean;
}

/** The page's colour: the kind's, or the plain page for "other" (an expense turned round, every account offered). */
function colourOf(kind: Kind): EntryKind | "other" {
  return kind === "other" ? "other" : kind;
}

function firstChoice(rows: RowState[]): string | null {
  return rows.find((r) => r.choice !== null)?.choice ?? null;
}

export function EntryScreen({ form, transactionId, back = null, startKind = null, categories }: ScreenProps) {
  const grouping = useGrouping();
  const places = usePlaces();
  const navigate = useNavigate();
  const toast = useToast();
  const save = useSaveEntry(transactionId);
  const remove = useDeleteTransaction();
  const submit = useSubmitOnce(save);
  const groups = form.groups;
  const [state, update] = useLines<EntryState>(() => {
    const start = startState(form, grouping);
    return startKind && startKind !== start.kind ? withKindChosen(start, startKind, groups) : start;
  });
  const [problem, setProblem] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [keypad] = useState(wantsKeypad);
  const [noteOpen, setNoteOpen] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const person =
    state.kind === "transfer" &&
    withPerson(
      [...state.credit, ...state.debit].map((r) => r.choice),
      groups,
    );
  const outside = person && (state.outside ?? false);
  const note = outside ? "" : noteForPeople(state, groups, grouping);
  const editing = transactionId !== undefined;
  const noteShown = noteOpen || state.comment !== "";
  const leave = () => void navigate(back ? safeNext(back) : "/transactions", { replace: true });

  const change = (next: Partial<EntryState>) => {
    update((now) => ({ ...now, ...next }));
  };

  // A transfer has no Split; coming back to an expense or income starts Simple (the people stay ticked). A person is
  // named only on an expense or an income.
  const kindChanged = (after: EntryState, before: EntryState): EntryState => {
    const withPerson = after.kind === "expense" || after.kind === "income";
    return {
      ...after,
      mode: shareable(after.kind) && shareable(before.kind) ? before.mode : "simple",
      payeePerson: withPerson ? before.payeePerson : null,
    };
  };

  const split = state.mode === "split" && shareable(state.kind);
  // A bill keeps the page's own rows, for what it was paid from; who shares it is one row that opens a sheet.
  const bill = split && state.kind === "expense";
  const amount = positive(state.total) ? tidyAmount(state.total, places).replace(/,/g, "") : "";

  const press = (key: Key) => {
    update((now) => {
      const raw = now.total.replace(/,/g, "");
      const next = key === "back" ? raw.slice(0, -1) : raw + key;
      return { ...now, total: groupAmount(cleanAmount(next, places), grouping) };
    });
  };

  const chooseMode = (mode: "simple" | "split") => {
    update((now) => {
      if (mode === "simple") return { ...now, mode };
      return {
        ...now,
        mode,
        payeePerson: null,
        incomeShare: carryIncome(now.incomeShare, firstChoice(now.credit), firstChoice(now.debit), groups),
      };
    });
  };

  const shareOf = (now: EntryState) =>
    now.kind === "income" ? incomeBody(now.incomeShare) : expenseBody(now.expenseShare);

  /** A shared bill's rows: the accounts it was paid from, and the category when this form is where it was chosen (one
   * already shared keeps the categories its entry has). */
  const billRows = () => {
    const paid = linesBody(state, places, ["credit"]);
    if (paid.rows === undefined || form.mode === "split" || firstChoice(state.debit) === null) return paid;
    const spent = linesBody(state, places, ["debit"]);
    return spent.rows === undefined ? spent : { rows: [...paid.rows, ...spent.rows] };
  };

  const send = () => {
    setProblem(null);
    if (split) {
      if (!amount) {
        setProblem("Enter the amount.");
        return;
      }
      const lines = bill ? billRows() : { rows: [] };
      if (lines.rows === undefined) {
        setProblem(lines.problem);
        return;
      }
      const body: EntryBody = {
        kind: state.kind,
        date: state.date,
        payee: state.payee,
        comment: state.comment,
        tags: state.tags,
        related_id: state.related?.id ?? null,
        payee_contact: null,
        rows: lines.rows,
        outside: false,
        total: amount,
        share: shareOf(state),
      };
      submit(body, {
        onSuccess: () => {
          toast(editing ? "Transaction updated" : state.kind === "income" ? "Income recorded" : "Expense recorded");
          leave();
        },
      });
      return;
    }
    const lines = linesBody(state, places);
    if (lines.problem !== undefined) {
      setProblem(lines.problem);
      return;
    }
    const body: EntryBody = {
      kind: state.kind,
      date: state.date,
      payee: state.payee,
      comment: state.comment,
      tags: state.tags,
      related_id: state.related?.id ?? null,
      payee_contact: state.payeePerson?.id ?? null,
      rows: lines.rows,
      outside,
    };
    submit(body, {
      onSuccess: (saved) => {
        toast(editing ? "Transaction updated" : saved.recorded === "transfer" ? "Recorded" : "Transaction saved");
        leave();
      },
    });
  };

  const colour = colourOf(state.kind);
  const kindName = colour === "other" ? "Other" : KIND_NAMES[colour];
  const date = (
    <DateChip
      short
      value={state.date}
      onChange={(day) => {
        update((now) => ({
          ...now,
          date: day,
          credit: datesFrom(now.credit, day),
          debit: datesFrom(now.debit, day),
        }));
      }}
    />
  );

  return (
    <div className={bold.page} data-entry-kind={colour}>
      <div className={bold.top}>
        <Link className={bold.round} to={back ? safeNext(back) : "/transactions"} aria-label="Close">
          <Icon name="close" />
        </Link>
        <button
          type="button"
          className={bold.kind}
          aria-haspopup="dialog"
          aria-label={`Kind: ${kindName}`}
          onClick={() => {
            setAsking(true);
          }}
        >
          {kindName}
          <Icon name="caret" />
        </button>
        <div className={bold.date}>{date}</div>
      </div>
      <h1 className="sr-only">{editing ? "Edit transaction" : "New transaction"}</h1>
      <form
        className={`${styles.form} ${bold.form}`}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <Lines
          state={state}
          update={update}
          groups={groups}
          accountTypes={form.account_types}
          autoFocus={!editing && onComputer()}
          hideSides={split && !bill}
          // Recording and categorising are two steps (2026-12-15, the owner's choice): a new entry asks for no category;
          // editing one still shows it, which is where a category is changed. A shared bill's are split on its page.
          noCategories={bill || !(categories ?? editing)}
          keypad={keypad}
          afterTotal={
            <div className={bold.payee}>
              <PayeeField
                value={state.payee}
                onChange={(payee) => {
                  change({ payee });
                }}
                person={state.payeePerson}
                onPerson={(payeePerson) => {
                  change({ payeePerson });
                }}
                editing={editing}
                canName={shareable(state.kind) && !split}
                placeholder="Add a payee"
              />
            </div>
          }
          below={
            <>
              {bill && (
                <SplitRow
                  share={state.expenseShare}
                  people={form.people}
                  total={amount}
                  onOpen={() => {
                    setSplitting(true);
                  }}
                />
              )}
              {/* Split and Note, and the related entry; the tags have their row above the keypad. */}
              <div className={bold.chips}>
                {shareable(state.kind) && !bill && (
                  <button
                    type="button"
                    className={bold.chip}
                    aria-pressed={split}
                    onClick={() => {
                      if (state.kind === "expense") setSplitting(true);
                      else chooseMode(split ? "simple" : "split");
                    }}
                  >
                    <Icon name="user" />
                    Split
                  </button>
                )}
                <button
                  type="button"
                  className={bold.chip}
                  aria-pressed={noteShown}
                  aria-label="Add a note"
                  onClick={() => {
                    setNoteOpen(true);
                  }}
                >
                  <Icon name="list" />
                  Note
                </button>
                <Related
                  value={state.related}
                  exclude={transactionId}
                  onChange={(related) => {
                    change({ related });
                  }}
                />
              </div>
              {noteShown && (
                <input
                  className={bold.note}
                  type="text"
                  maxLength={200}
                  placeholder="Note"
                  aria-label="Note"
                  value={state.comment}
                  autoFocus={noteOpen && !state.comment}
                  onChange={(event) => {
                    change({ comment: event.target.value });
                  }}
                />
              )}

              {person && (
                <>
                  <div className={styles2.seg} role="radiogroup" aria-label="Inside or outside the budget">
                    {([false, true] as const).map((o) => (
                      <label key={String(o)}>
                        <input
                          type="radio"
                          name="outside"
                          checked={(state.outside ?? false) === o}
                          onChange={() => {
                            // The category a crossing row says goes with the side it was chosen for.
                            update((now) => ({
                              ...now,
                              outside: o,
                              credit: now.credit.map((r) => ({ ...r, category: null })),
                              debit: now.debit.map((r) => ({ ...r, category: null })),
                            }));
                          }}
                        />
                        <span>{o ? "Outside the budget" : "Inside the budget"}</span>
                      </label>
                    ))}
                  </div>
                  {outside && (
                    <p className={styles.personNote} data-testid="outside-note">
                      A large loan kept out of the budget: it does not count in Unallocated. Money from a Cash or Credit
                      account still leaves the budget: say which envelopes paid on its page.
                    </p>
                  )}
                </>
              )}

              {split && state.kind === "income" && (
                <IncomeShareEditor
                  share={state.incomeShare}
                  people={form.people}
                  groups={groups}
                  onChange={(incomeShare) => {
                    change({ incomeShare });
                  }}
                />
              )}
              {split && !bill && form.people.length > 0 && (
                <SharePreview
                  ask={
                    amount
                      ? {
                          total: amount,
                          date: state.date,
                          payee: state.payee,
                          share: shareOf(state),
                        }
                      : null
                  }
                />
              )}
            </>
          }
        />

        {/* Always in the page, hidden while empty: a live region that appears with its text is not read out. */}
        <p className={styles.personNote} data-testid="person-note" aria-live="polite" hidden={!note}>
          {note}
        </p>
        {(problem ?? (save.isError ? messageOf(save.error) : null)) && (
          <p className={styles.error} role="alert">
            {problem ?? messageOf(save.error)}
          </p>
        )}
        <TagRow
          tags={state.tags}
          payee={state.payee}
          onTags={(tags) => {
            change({ tags });
          }}
        />
        {keypad && <Keypad onKey={press} places={places} />}
        <div className={`${styles.actions} ${bold.actions}`}>
          <button
            type="submit"
            className={`${styles.primary} ${bold.save}`}
            disabled={save.isPending}
            aria-busy={save.isPending}
          >
            {editing ? "Save changes" : colour === "other" ? "Save" : `Save ${colour}`}
          </button>
        </div>
      </form>

      {editing && (
        <section className={styles.danger}>
          {remove.isError && (
            <p className={styles.error} role="alert">
              {messageOf(remove.error)}
            </p>
          )}
          <button
            type="button"
            className={styles.dangerButton}
            disabled={remove.isPending}
            onClick={() => {
              if (!window.confirm(ASK)) return;
              remove.mutate(transactionId, { onSuccess: leave });
            }}
          >
            <Icon name="trash" />
            Delete transaction
          </button>
        </section>
      )}

      {splitting && (
        <SplitSheet
          share={state.expenseShare}
          people={form.people}
          total={amount}
          onDone={(expenseShare) => {
            change({ expenseShare });
            chooseMode(expenseShare.people.length > 0 ? "split" : "simple");
            setSplitting(false);
          }}
          onClose={() => {
            setSplitting(false);
          }}
        />
      )}

      <KindSheet
        open={asking}
        current={state.kind}
        onClose={() => {
          setAsking(false);
        }}
        onPick={(kind) => {
          update((now) => kindChanged(withKindChosen(now, kind, groups), now));
        }}
      />
    </div>
  );
}

/** What a transfer with a person does, said under the form: for the last row,
 * From then To, that names a person; nothing when nobody is on the entry. */
function noteForPeople(state: LinesState, groups: PickGroup[], grouping: Grouping): string {
  const people = new Map((groups.find((g) => g.title === "People")?.options ?? []).map((o) => [o.id, o]));
  let note = "";
  for (const [rows, toThem] of [
    [state.credit, false],
    [state.debit, true],
  ] as const) {
    for (const row of rows) {
      const person = row.choice === null ? undefined : people.get(row.choice);
      if (person) {
        note = personNote(
          { name: person.label, owes: person.balance ?? "0" },
          toThem,
          row.amount,
          state.total,
          grouping,
        );
      }
    }
  }
  return note;
}
