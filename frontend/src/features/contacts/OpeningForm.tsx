// Adding or editing what a contact already owed before finode. Once part of it was paid back, who
// owes whom stays as it is and the amount can't go below what was paid (the server says so).
import { useState } from "react";
import { useParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useGrouping, usePlaces } from "../../hooks/currency";
import { useToast } from "../../hooks/toast";
import { useGoBack } from "../../hooks/trail";
import form from "../../components/Forms.module.css";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { groupAmount, tidyAmount } from "../../lib/amount";
import { formatMoney } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import { type Direction, OpeningFields } from "./OpeningFields";
import styles from "./Contacts.module.css";
import { type OpeningFormView, type OpeningUpdate, useAddOpening, useOpeningForm, useUpdateOpening } from "./queries";

function FormBody({
  view,
  contactId,
  transactionId,
}: {
  view: OpeningFormView;
  contactId: string;
  transactionId: string | undefined;
}) {
  const grouping = useGrouping();
  const places = usePlaces();
  const toast = useToast();
  const goBack = useGoBack();
  const add = useAddOpening(contactId);
  const update = useUpdateOpening(transactionId ?? "");
  const [direction, setDirection] = useState<Direction>(view.direction);
  const [amount, setAmount] = useState(view.amount ? groupAmount(view.amount, grouping) : "");
  const [since, setSince] = useState(view.date);
  const [note, setNote] = useState(view.description);
  const [outside, setOutside] = useState(view.outside);
  const [problem, setProblem] = useState<string | null>(null);
  const back = `/contacts/${contactId}`;
  const name = view.contact_name;
  const pending = add.isPending || update.isPending;

  const done = (said: string) => () => {
    toast(said);
    goBack(back);
  };
  const failed = (e: unknown) => {
    setProblem(messageOf(e));
  };

  const submit = () => {
    setProblem(null);
    const typed = tidyAmount(amount, places).replace(/,/g, "");
    if (!typed) {
      setProblem("enter the amount!");
      return;
    }
    const description = note.trim() ? note.trim() : null;
    if (!view.editing) {
      add.mutate(
        { direction, amount: typed, date: since, description, outside },
        { onSuccess: done("Opening balance added"), onError: failed },
      );
      return;
    }
    const changes: OpeningUpdate = {};
    if (direction !== view.direction) changes.direction = direction;
    if (!view.amount || !sameAmount(typed, view.amount)) changes.amount = typed;
    if (since !== view.date) changes.date = since;
    if (description !== (view.description || null)) changes.description = description;
    if (Object.keys(changes).length === 0) {
      goBack(back);
      return;
    }
    update.mutate(changes, { onSuccess: done("Opening balance saved"), onError: failed });
  };

  return (
    <>
      <InBar>
        <BackLink className={look.back} to={back}>
          <Icon name="back" />
          {name}
        </BackLink>
      </InBar>
      <h1 className={form.title}>{view.editing ? "Edit opening balance" : "Opening balance"}</h1>
      {view.editing ? (
        view.paid && (
          <p className={styles.warn}>
            {formatMoney(view.paid, grouping)} of this has been paid back. The amount can&apos;t go below that, and who
            owes whom can&apos;t change.
          </p>
        )
      ) : (
        <p className={styles.lead}>
          What {name} already owed before you started with finode. None of your accounts move;{" "}
          {outside
            ? "outside the budget it does not count in Unallocated (a large loan)."
            : "it counts in Unallocated."}
        </p>
      )}
      <form
        className={form.form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        {view.editing ? (
          view.outside && <p className={styles.hint}>Outside the budget.</p>
        ) : (
          <div className={form.seg} role="radiogroup" aria-label="Inside or outside the budget">
            {([false, true] as const).map((o) => (
              <label key={String(o)}>
                <input
                  type="radio"
                  name="opening_outside"
                  checked={outside === o}
                  onChange={() => {
                    setOutside(o);
                  }}
                />
                <span>{o ? "Outside the budget" : "Inside the budget"}</span>
              </label>
            ))}
          </div>
        )}
        <OpeningFields
          choices={view.paid ? null : [`${name} owes you`, `You owe ${name}`]}
          direction={direction}
          onDirection={setDirection}
          amount={amount}
          onAmount={setAmount}
          since={since}
          onSince={setSince}
        />
        <label>
          Note (optional)
          <input
            type="text"
            maxLength={200}
            value={note}
            onChange={(event) => {
              setNote(event.target.value);
            }}
          />
        </label>
        {problem && (
          <p className={form.error} role="alert">
            {problem}
          </p>
        )}
        <div>
          <button type="submit" className={form.primary} disabled={pending} aria-busy={pending}>
            {view.editing ? "Save changes" : "Add opening balance"}
          </button>
        </div>
      </form>
    </>
  );
}

export function OpeningForm() {
  const { contactId = "", transactionId } = useParams();
  const query = useOpeningForm(contactId, transactionId);
  if (query.isError)
    return (
      <LoadError
        error={query.error}
        onRetry={() => void query.refetch()}
        gone={{ what: "contact", to: "/contacts", list: "Contacts" }}
      />
    );
  if (!query.data) return <h1 className="sr-only">Opening balance</h1>;
  return (
    <FormBody key={transactionId ?? "new"} view={query.data} contactId={contactId} transactionId={transactionId} />
  );
}
