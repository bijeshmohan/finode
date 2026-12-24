// The Add / Edit screen, a quiet page (the owner's choice, 2026-12-24): what kind of entry, the amount with + Payee right
// under it, a row for each account, category and envelope (components/lines/Lines), and the keypad. The rest waits in the
// "…" beside Save, and once said reads as quiet text under the payee. The server decides what the choices record
// (services/entry.py); this screen only sends them.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { useGrouping, usePlaces } from "../../app/currency";
import { useToast } from "../../app/toast";
import { useGoBack } from "../../app/trail";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { type EntryKind, KIND_NAMES, KindSheet } from "../../components/KindSheet";
import { DateChip } from "../../components/lines/DateChip";
import { canSwap, isAccount, type Kind, labelOf, withPerson } from "../../components/lines/kinds";
import { type BillShare, layOut, linesBody, type LinesState } from "../../components/lines/layout";
import { Lines, swapped, type Typing, withKindChosen } from "../../components/lines/Lines";
import { datesFrom, type RowState, startRows, withAmount } from "../../components/lines/rows";
import { cleanAmount, type Grouping, groupAmount, tidyAmount } from "../../lib/amount";
import { safeNext } from "../../lib/safeNext";
import { allocation, personNote, positive, sumOf } from "../../lib/split";
import { useDeleteTransaction } from "../transactions/queries";
import styles from "../../components/lines/Form.module.css";
import { PayeeField } from "../../components/lines/PayeeField";
import type { PickGroup } from "../../components/lines/queries";
import { EntryMenu, type MenuItem } from "./EntryMenu";
import { PostingSheet, RelatedEntrySheet } from "./MoreSheet";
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
import { RelatedSheet, useRowName } from "./RelatedPicker";
import { askOf, SplitRow, SplitSheet } from "./SplitSheet";
import bold from "./EntryPage.module.css";
import { type Key, Keypad, wantsKeypad } from "./Keypad";
import { TagRow } from "./TagRow";
import { type EntryBody, type EntryFormView, useFreshPreview, useSaveEntry } from "./queries";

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

function startState(form: EntryFormView, grouping: Grouping, places: number): EntryState {
  // What no picker offers is not chosen: a line on plain Expenses waits for its category.
  const offered = (rows: EntryFormView["from_rows"]) =>
    rows.map((r) => (labelOf(r.choice, form.groups) === null ? { ...r, choice: null } : r));
  const start: EntryState = {
    kind: form.kind,
    total: form.total ? groupAmount(form.total.replace(/\.0+$/, ""), grouping) : "",
    payee: form.payee,
    payeePerson: form.payee_person,
    date: form.date,
    credit: startRows(offered(form.from_rows), grouping),
    debit: startRows(offered(form.to_rows), grouping),
    envelopes: [],
    comment: form.comment,
    tags: form.tags,
    related: form.related,
    mode: form.mode,
    expenseShare: startExpense(form.expense_share, grouping),
    incomeShare: startIncome(form.income_share, grouping),
    outside: form.outside,
  };
  // An entry's envelopes may cover only some of what they could: they start against all of it.
  const paid = form.mode === "split" && form.kind === "expense" ? billOf(form) : null;
  const { whole } = layOut(start, form.groups, places, paid);
  const held = form.envelope_rows.map((r) => ({ choice: r.envelope_id, amount: r.amount, posted_on: null }));
  return { ...start, envelopes: startRows(held, grouping, whole.envelopes) };
}

/** An edited bill's own share, as its entry has it (its categories add up to it); the preview says it again. */
function billOf(form: EntryFormView): BillShare {
  const mine = sumOf(form.to_rows.map((r) => r.amount ?? ""));
  return { mine, owed: allocation(form.total ?? "", [mine], 8).left };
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
}

/** The page's colour: the kind's, or the plain page for "other" (an expense turned round, every account offered). */
function colourOf(kind: Kind): EntryKind | "other" {
  return kind === "other" ? "other" : kind;
}

function firstChoice(rows: RowState[]): string | null {
  return rows.find((r) => r.choice !== null)?.choice ?? null;
}

export function EntryScreen({ form, transactionId, back = null, startKind = null }: ScreenProps) {
  const grouping = useGrouping();
  const places = usePlaces();
  const goBack = useGoBack();
  const toast = useToast();
  const save = useSaveEntry(transactionId);
  const remove = useDeleteTransaction();
  const submit = useSubmitOnce(save);
  const rowName = useRowName();
  const groups = form.groups;
  const [state, update] = useState<EntryState>(() => {
    const start = startState(form, grouping, places);
    return startKind && startKind !== start.kind ? withKindChosen(start, startKind, groups) : start;
  });
  const [problem, setProblem] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [keypad] = useState(wantsKeypad);
  const [noteOpen, setNoteOpen] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const [payeeOpen, setPayeeOpen] = useState(false);
  const [tagging, setTagging] = useState(false);
  // What the "…" menu opens in a sheet: the posting days, the related entry, or the search for one.
  const [sheet, setSheet] = useState<"posting" | "related" | "find" | null>(null);
  const [typing, setTyping] = useState<Typing>(null);
  const person =
    state.kind === "transfer" &&
    withPerson(
      [...state.credit, ...state.debit].map((r) => r.choice),
      groups,
    );
  const outside = person && (state.outside ?? false);
  const note = outside ? "" : noteForPeople(state, groups, grouping);
  const editing = transactionId !== undefined;
  const closeSheet = () => {
    setSheet(null);
  };
  const leave = () => {
    goBack(back ? safeNext(back) : "/transactions");
  };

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

  // What is yours of a bill, from the server; "" while it is being worked out.
  const { query: preview, fresh } = useFreshPreview(bill ? askOf(amount, state.expenseShare) : null);
  const worked = fresh && !preview.isError ? preview.data?.expense : undefined;
  const share: BillShare | null = bill ? { mine: worked?.user_share ?? "", owed: worked?.others_owe ?? "" } : null;
  const laid = layOut(state, groups, places, share);

  /** A key goes into the row being typed, else into the amount. The row that takes the rest is typed over. */
  const press = (key: Key) => {
    const typed = (was: string) => {
      // A row written out whole (900.00) is typed on from its last digit that counts.
      const raw = was.replace(/,/g, "").replace(new RegExp(`\\.0{${String(Math.max(places, 1))}}$`), "");
      return groupAmount(cleanAmount(key === "back" ? raw.slice(0, -1) : raw + key, places), grouping);
    };
    update((now) => {
      const row = typing && now[typing.part].find((r) => r.key === typing.key);
      if (typing && row && now[typing.part].length > 1) {
        return { ...now, [typing.part]: withAmount(now[typing.part], row.key, typed(row.amount)) };
      }
      return { ...now, total: typed(now.total) };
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

  const send = () => {
    setProblem(null);
    if (split) {
      if (!amount) {
        setProblem("Enter the amount.");
        return;
      }
      // Until the server has worked out your share, one category stands for all of it; a split needs its figures.
      const waiting = share?.mine === "";
      if (waiting && (state.debit.length > 1 || state.envelopes.length > 0)) {
        setProblem(preview.isError ? messageOf(preview.error) : "Working out your share: try again in a moment.");
        return;
      }
      const known = waiting ? layOut(state, groups, places, { mine: amount, owed: "" }) : laid;
      const lines = bill ? linesBody(state, known, groups, form.envelopes, places) : { rows: [], envelopes: null };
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
        envelopes: lines.envelopes,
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
    const lines = linesBody(state, laid, groups, form.envelopes, places);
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
      envelopes: lines.envelopes,
      outside,
    };
    submit(body, {
      onSuccess: (saved) => {
        toast(editing ? "Transaction updated" : saved.recorded === "transfer" ? "Recorded" : "Transaction saved");
        leave();
      },
    });
  };

  // The accounts' lines, which may post on a day of their own.
  const postings = (split && !bill ? [] : (["credit", "debit"] as const)).flatMap((side) =>
    state[side]
      .filter((r) => isAccount(r.choice, groups))
      .map((r) => ({ key: r.key, name: labelOf(r.choice, groups) ?? "The account", date: r.postedOn ?? state.date })),
  );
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

  const menu: MenuItem[] = [
    {
      icon: "tag",
      label: "Tags",
      onPick: () => {
        setTagging(!tagging);
      },
    },
    ...(shareable(state.kind)
      ? [
          {
            icon: "user" as const,
            label: split && !bill ? "Don't split" : "Split with people",
            onPick: () => {
              if (state.kind === "expense") setSplitting(true);
              else chooseMode(split ? "simple" : "split");
            },
          },
        ]
      : []),
    {
      icon: "list",
      label: "Note",
      onPick: () => {
        setNoteOpen(true);
      },
    },
    ...(canSwap(state.kind)
      ? [
          {
            icon: "swap" as const,
            label: "Swap From and To",
            onPick: () => {
              setTyping(null);
              update(swapped);
            },
          },
        ]
      : []),
    ...(postings.length > 0
      ? [
          {
            icon: "calendar" as const,
            label: "Posting day",
            onPick: () => {
              setSheet("posting");
            },
          },
        ]
      : []),
    {
      icon: "link",
      label: "Related entry",
      onPick: () => {
        setSheet(state.related ? "related" : "find");
      },
    },
  ];

  return (
    <div className={keypad ? `${bold.page} ${bold.touch}` : bold.page} data-entry-kind={colour}>
      <div className={bold.top}>
        <BackLink className={bold.round} to={back ? safeNext(back) : "/transactions"} aria-label="Close">
          <Icon name="close" />
        </BackLink>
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
          laid={laid}
          groups={groups}
          envelopes={form.envelopes}
          typing={typing}
          onTyping={setTyping}
          accountTypes={form.account_types}
          autoFocus={!editing && onComputer()}
          hideSides={split && !bill}
          keypad={keypad}
          afterTotal={
            <>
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
                  open={payeeOpen}
                  onOpen={() => {
                    setPayeeOpen(true);
                  }}
                  onClose={() => {
                    setPayeeOpen(false);
                  }}
                />
              </div>
              {(bill || state.tags.length > 0 || state.related !== null || (state.comment !== "" && !noteOpen)) && (
                <div className={bold.said}>
                  {bill && (
                    <SplitRow
                      className={bold.quiet}
                      share={state.expenseShare}
                      people={form.people}
                      total={amount}
                      onOpen={() => {
                        setSplitting(true);
                      }}
                    />
                  )}
                  {state.tags.length > 0 && (
                    <button
                      type="button"
                      className={bold.quiet}
                      aria-label={`Tags: ${state.tags.join(", ")}`}
                      aria-expanded={tagging}
                      onClick={() => {
                        setTagging(!tagging);
                      }}
                    >
                      <Icon name="tag" />
                      <span>{state.tags.join(", ")}</span>
                    </button>
                  )}
                  {state.comment !== "" && !noteOpen && (
                    <button
                      type="button"
                      className={bold.quiet}
                      aria-label={`Note: ${state.comment}`}
                      onClick={() => {
                        setNoteOpen(true);
                      }}
                    >
                      <Icon name="list" />
                      <span>{state.comment}</span>
                    </button>
                  )}
                  {state.related && (
                    <button
                      type="button"
                      className={bold.quiet}
                      aria-haspopup="dialog"
                      onClick={() => {
                        setSheet("related");
                      }}
                    >
                      <Icon name="link" />
                      <span>{`Related to ${rowName(state.related)}`}</span>
                    </button>
                  )}
                </div>
              )}
              {noteOpen && (
                <input
                  className={bold.note}
                  type="text"
                  maxLength={200}
                  placeholder="Note"
                  aria-label="Note"
                  enterKeyHint="done"
                  value={state.comment}
                  // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the field opens because the person asked to type in it
                  autoFocus
                  onChange={(event) => {
                    change({ comment: event.target.value });
                  }}
                  onBlur={() => {
                    setNoteOpen(false);
                  }}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter" && event.key !== "Escape") return;
                    event.preventDefault(); // Enter ends the note, it does not save the entry
                    setNoteOpen(false);
                  }}
                />
              )}
            </>
          }
          below={
            <>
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
                            change({ outside: o });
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
        {tagging && (
          <TagRow
            tags={state.tags}
            payee={state.payee}
            onTags={(tags) => {
              change({ tags });
            }}
          />
        )}
        {keypad && <Keypad onKey={press} places={places} />}
        <div className={`${styles.actions} ${bold.actions}`}>
          <EntryMenu items={menu} />
          <button
            type="submit"
            className={`${styles.primary} ${bold.save}`}
            disabled={save.isPending}
            aria-busy={save.isPending}
          >
            {editing ? "Save changes" : "Save"}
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

      {sheet === "posting" && (
        <PostingSheet
          date={state.date}
          postings={postings}
          onPosting={(key, postedOn) => {
            const set = (rows: RowState[]) => rows.map((r) => (r.key === key ? { ...r, postedOn } : r));
            update((now) => ({ ...now, credit: set(now.credit), debit: set(now.debit) }));
          }}
          onClose={closeSheet}
        />
      )}
      {sheet === "related" && state.related && (
        <RelatedEntrySheet
          related={state.related}
          onRemove={() => {
            change({ related: null });
            closeSheet();
          }}
          onChange={() => {
            setSheet("find");
          }}
          onClose={closeSheet}
        />
      )}
      {sheet === "find" && (
        <RelatedSheet
          exclude={transactionId}
          onClose={closeSheet}
          onPick={(related) => {
            change({ related });
            closeSheet();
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
          setTyping(null);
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
