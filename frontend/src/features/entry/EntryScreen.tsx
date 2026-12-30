// The Add / Edit screen, a form (the owner's choice, 2026-12-25): what kind of entry, the amount with + Payee right under
// it, a card with a labelled part for the accounts, the categories and the envelopes (components/lines/Lines), and a card
// with the date and whatever else was said. What is not said yet waits in a quiet line under them. The server decides
// what the choices record (services/entries/entry.py); this screen only sends them.
import { useEffect, useRef, useState } from "react";

import { messageOf } from "../../api/messages";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { useGrouping, usePlaces } from "../../hooks/currency";
import { useToast } from "../../hooks/toast";
import { useGoBack } from "../../hooks/trail";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { type EntryKind, KIND_NAMES, KindDot, KindSheet } from "../../components/KindSheet";
import { DateChip } from "../../components/lines/DateChip";
import { canSwap, isAccount, type Kind, labelOf, withContact } from "../../components/lines/kinds";
import { type BillShare, layOut, linesBody, type LinesState } from "../../components/lines/layout";
import { Lines, swapped, type Typing, withKindChosen } from "../../components/lines/Lines";
import { datesFrom, type RowState, startRows } from "../../components/lines/rows";
import { type Grouping, groupAmount, tidyAmount } from "../../lib/amount";
import { safeNext } from "../../lib/safeNext";
import { allocation, contactNote, positive, sumOf } from "../../lib/split";
import { useDeleteTransaction } from "../../components/entries/queries";
import styles from "../../components/lines/Form.module.css";
import lineStyles from "../../components/lines/Lines.module.css";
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
import { askOf, SplitPart, SplitSheet } from "./SplitSheet";
import bold from "./EntryPage.module.css";
import { TagRow } from "./TagRow";
import { type EntryBody, type EntryFormView, useFreshPreview, useSaveEntry } from "./queries";

const ASK = "Delete this transaction? Account balances will change. This cannot be undone.";

export interface EntryState extends LinesState {
  payee: string;
  payeeContact: { id: string; name: string } | null;
  comment: string;
  tags: string[];
  related: EntryFormView["related"];
  /** "split": an expense or an income shared with contacts. */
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
    payeeContact: form.payee_contact,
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
  // A shared bill's rows are of your own share already.
  const typedFor = paid ? { debit: paid.mine, envelopes: whole.envelopes } : {};
  const held = form.envelope_rows.map((r) => ({ choice: r.envelope_id, amount: r.amount, posted_on: null }));
  return { ...start, envelopes: startRows(held, grouping, whole.envelopes), typedFor };
}

/** An edited bill's own share, as its entry has it (its categories add up to it); the preview says it again. */
function billOf(form: EntryFormView): BillShare {
  const mine = sumOf(form.to_rows.map((r) => r.amount ?? ""));
  return { mine, owed: allocation(form.total ?? "", [mine], 8).left };
}

const shareable = (kind: Kind) => kind === "expense" || kind === "income";

interface ScreenProps {
  form: EntryFormView;
  /** The entry being edited. */
  transactionId?: string;
  /** Where to go after saving or deleting (inside the app only). */
  back?: string | null;
  /** The kind chosen on the + sheet, when it differs from where the form starts. */
  startKind?: EntryKind | null;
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
  const [noteOpen, setNoteOpen] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const [payeeOpen, setPayeeOpen] = useState(false);
  const [tagging, setTagging] = useState(false);
  const tagsRow = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!tagging) return;
    // A touch, or a Tab, elsewhere ends the choosing: the row then only names the tags.
    const elsewhere = (event: Event) => {
      if (event.target instanceof Node && !tagsRow.current?.contains(event.target)) setTagging(false);
    };
    document.addEventListener("pointerdown", elsewhere);
    document.addEventListener("focusin", elsewhere);
    return () => {
      document.removeEventListener("pointerdown", elsewhere);
      document.removeEventListener("focusin", elsewhere);
    };
  }, [tagging]);
  // What the "…" menu opens in a sheet: the posting days, the related entry, or the search for one.
  const [sheet, setSheet] = useState<"posting" | "related" | "find" | null>(null);
  const [typing, setTyping] = useState<Typing>(null);
  const contact =
    state.kind === "transfer" &&
    withContact(
      [...state.credit, ...state.debit].map((r) => r.choice),
      groups,
    );
  const outside = contact && state.outside === true;
  const note = outside ? "" : noteForContacts(state, groups, grouping);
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

  // A transfer has no Split; coming back to an expense or income starts Simple (the contacts stay ticked). A person is
  // named only on an expense or an income.
  const kindChanged = (after: EntryState, before: EntryState): EntryState => {
    const withContact = after.kind === "expense" || after.kind === "income";
    return {
      ...after,
      mode: shareable(after.kind) && shareable(before.kind) ? before.mode : "simple",
      payeeContact: withContact ? before.payeeContact : null,
    };
  };

  const nobody = state.kind === "expense" && state.expenseShare.contacts.length === 0;
  const split = state.mode === "split" && shareable(state.kind) && !nobody;
  // A bill keeps the page's own rows, for what it was paid from; who shares it is one row that opens a sheet.
  const bill = split && state.kind === "expense";
  const amount = positive(state.total) ? tidyAmount(state.total, places).replace(/,/g, "") : "";

  // What is yours of a bill, from the server; "" while it is being worked out.
  const { query: preview, fresh } = useFreshPreview(bill ? askOf(amount, state.expenseShare) : null);
  const worked = fresh && !preview.isError ? preview.data?.expense : undefined;
  const share: BillShare | null = bill ? { mine: worked?.user_share ?? "", owed: worked?.others_owe ?? "" } : null;
  const laid = layOut(state, groups, places, share);

  const chooseMode = (mode: "simple" | "split") => {
    update((now) => {
      if (mode === "simple") return { ...now, mode };
      return {
        ...now,
        mode,
        payeeContact: null,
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
      if (waiting && (state.debit.length > 1 || state.debit.some((r) => r.touched) || state.envelopes.length > 0)) {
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
      payee_contact: state.payeeContact?.id ?? null,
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
      .map((r) => ({ key: r.key, name: String(labelOf(r.choice, groups)), date: r.postedOn ?? state.date })),
  );
  const kindName = state.kind === "other" ? "Other" : KIND_NAMES[state.kind];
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
    <div className={bold.page}>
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
          {state.kind !== "other" && <KindDot kind={state.kind} small />}
          {kindName}
          <Icon name="caret" />
        </button>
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
          autoFocus={!editing && state.total === ""}
          hideSides={split && !bill}
          shared={
            shareable(state.kind) && (
              <SplitPart
                share={bill ? state.expenseShare : null}
                opens={state.kind === "expense"}
                contacts={form.contacts}
                total={amount}
                onOpen={() => {
                  if (state.kind === "expense") setSplitting(true);
                  else chooseMode("split");
                }}
              />
            )
          }
          afterTotal={
            <div className={bold.payee}>
              <PayeeField
                value={state.payee}
                onChange={(payee) => {
                  change({ payee });
                }}
                contact={state.payeeContact}
                onContact={(payeeContact) => {
                  change({ payeeContact });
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
          }
          below={
            <>
              {contact && (
                <>
                  <div className={styles2.seg} role="radiogroup" aria-label="Inside or outside the budget">
                    {([false, true] as const).map((o) => (
                      <label key={String(o)}>
                        <input
                          type="radio"
                          name="outside"
                          checked={outside === o}
                          onChange={() => {
                            change({ outside: o });
                          }}
                        />
                        <span>{o ? "Outside the budget" : "Inside the budget"}</span>
                      </label>
                    ))}
                  </div>
                  {outside && (
                    <p className={styles.contactNote} data-testid="outside-note">
                      A large loan kept out of the budget: it does not count in Unallocated. Money from a Cash or Credit
                      account still leaves the budget: say which envelopes paid on its page.
                    </p>
                  )}
                </>
              )}

              {split && state.kind === "income" && (
                <IncomeShareEditor
                  share={state.incomeShare}
                  contacts={form.contacts}
                  groups={groups}
                  onChange={(incomeShare) => {
                    change({ incomeShare });
                  }}
                />
              )}
              {split && !bill && form.contacts.length > 0 && (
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

        <div className={lineStyles.card}>
          <div className={lineStyles.group}>
            <span className={lineStyles.label}>Date</span>
            <div className={`${lineStyles.rows} ${bold.date}`}>{date}</div>
          </div>
          {(tagging || state.tags.length > 0) && (
            <section ref={tagsRow} className={lineStyles.group} aria-label="The tags">
              <span className={lineStyles.label}>Tags</span>
              <div className={`${lineStyles.rows} ${bold.fact}`}>
                {tagging ? (
                  <TagRow
                    tags={state.tags}
                    payee={state.payee}
                    onTags={(tags) => {
                      change({ tags });
                    }}
                  />
                ) : (
                  <button
                    type="button"
                    className={bold.said}
                    aria-label={`Tags: ${state.tags.join(", ")}`}
                    onClick={() => {
                      setTagging(true);
                    }}
                  >
                    {state.tags.join(", ")}
                  </button>
                )}
              </div>
            </section>
          )}
          {(noteOpen || state.comment !== "") && (
            <section className={lineStyles.group} aria-label="The note">
              <span className={lineStyles.label}>Note</span>
              <div className={`${lineStyles.rows} ${bold.fact}`}>
                <input
                  className={bold.note}
                  type="text"
                  maxLength={200}
                  aria-label="Note"
                  enterKeyHint="done"
                  value={state.comment}
                  // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the row opens because the person asked to type in it
                  autoFocus={noteOpen}
                  onChange={(event) => {
                    setNoteOpen(true); // emptied while typing, the row stays until it is left
                    change({ comment: event.target.value });
                  }}
                  onBlur={() => {
                    setNoteOpen(false);
                  }}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter" && event.key !== "Escape") return;
                    event.preventDefault(); // Enter ends the note, it does not save the entry
                    event.currentTarget.blur();
                  }}
                />
              </div>
            </section>
          )}
          {state.related && (
            <section className={lineStyles.group} aria-label="Related">
              <span className={lineStyles.label}>Related</span>
              <div className={`${lineStyles.rows} ${bold.fact}`}>
                <button
                  type="button"
                  className={bold.said}
                  aria-haspopup="dialog"
                  aria-label={`Related to ${rowName(state.related)}`}
                  onClick={() => {
                    setSheet("related");
                  }}
                >
                  {rowName(state.related)}
                </button>
              </div>
            </section>
          )}
        </div>

        {/* What the entry may also say, until it does. */}
        <div className={bold.add} role="group" aria-label="Add to this entry">
          {split && state.kind === "income" && (
            <button
              type="button"
              onClick={() => {
                chooseMode("simple");
              }}
            >
              <Icon name="user" />
              {"Don't split"}
            </button>
          )}
          {!tagging && state.tags.length === 0 && (
            <button
              type="button"
              onClick={() => {
                setTagging(true);
              }}
            >
              <Icon name="hash" />
              Tags
            </button>
          )}
          {!noteOpen && state.comment === "" && (
            <button
              type="button"
              onClick={() => {
                setNoteOpen(true);
              }}
            >
              <Icon name="list" />
              Note
            </button>
          )}
          <EntryMenu items={menu} />
        </div>

        {/* Always in the page, hidden while empty: a live region that appears with its text is not read out. */}
        <p className={styles.contactNote} data-testid="contact-note" aria-live="polite" hidden={!note}>
          {note}
        </p>
        {(problem ?? (save.isError ? messageOf(save.error) : null)) && (
          <p className={styles.error} role="alert">
            {problem ?? messageOf(save.error)}
          </p>
        )}
        <div className={`${styles.actions} ${bold.actions}`}>
          <button type="submit" className={styles.primary} disabled={save.isPending} aria-busy={save.isPending}>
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
          contacts={form.contacts}
          total={amount}
          onDone={(expenseShare) => {
            change({ expenseShare });
            chooseMode(expenseShare.contacts.length > 0 ? "split" : "simple");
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

/** What a transfer with a contact does, said under the form: for the last row,
 * From then To, that names a contact; nothing when nobody is on the entry. */
function noteForContacts(state: LinesState, groups: PickGroup[], grouping: Grouping): string {
  const contacts = new Map<string | null, PickGroup["options"][number]>(
    groups.filter((g) => g.title === "Contacts").flatMap((g) => g.options.map((o) => [o.id, o] as const)),
  );
  let note = "";
  for (const [rows, toThem] of [
    [state.credit, false],
    [state.debit, true],
  ] as const) {
    for (const row of rows) {
      const contact = contacts.get(row.choice);
      if (contact) {
        /* v8 ignore next -- @preserve: a contact always says what is owed */
        note = contactNote(
          { name: contact.label, owes: contact.balance ?? "0" },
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
