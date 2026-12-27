// Letting a debt go: what a contact owes you and you won't ask back (spending, under a spending category), or what you
// owed them and they let you off (earning, under an earning one). No money moves; it crosses the budget's edge, so it
// takes a category. What is owed outside the budget (`?outside=1`) is let go outside it, with no category. The server
// offers what is owed and refuses more.
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useGrouping, usePlaces } from "../../hooks/currency";
import { useToast } from "../../hooks/toast";
import { useGoBack } from "../../hooks/trail";
import { AmountField } from "../../components/AmountField";
import form from "../../components/Forms.module.css";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { Picker } from "../../components/lines/Picker";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { groupAmount, tidyAmount } from "../../lib/amount";
import { formatMoney } from "../../lib/money";
import styles from "./Contacts.module.css";
import { type ForgiveFormView, useForgive, useForgiveForm } from "./queries";

function FormBody({ view, contactId }: { view: ForgiveFormView; contactId: string }) {
  const grouping = useGrouping();
  const places = usePlaces();
  const toast = useToast();
  const goBack = useGoBack();
  const forgive = useForgive(contactId);
  const [amount, setAmount] = useState(groupAmount(view.owed, grouping));
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const [day, setDay] = useState(view.date);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const back = `/contacts/${contactId}`;
  const name = view.contact_name;
  const direction = view.direction;
  const options = view.categories.flatMap((g) => g.options);
  const chosen = options.find((o) => o.id === categoryId)?.label ?? "Choose…";

  const intro = (
    <InBar>
      <BackLink className={look.back} to={back}>
        <Icon name="back" />
        {name}
      </BackLink>
    </InBar>
  );
  if (direction === null) {
    return (
      <>
        {intro}
        <h1 className={form.title}>Forgive</h1>
        <p className={styles.lead}>Nothing is owed between you and {name}: there is nothing to forgive.</p>
      </>
    );
  }
  const theyOwe = direction === "receivable";

  const submit = () => {
    setProblem(null);
    const typed = tidyAmount(amount, places).replace(/,/g, "");
    if (!typed) {
      setProblem("enter the amount!");
      return;
    }
    if (!categoryId && !view.outside) {
      setProblem("choose a category!");
      return;
    }
    forgive.mutate(
      {
        direction,
        amount: typed,
        category_id: view.outside ? null : categoryId,
        date: day,
        description: note.trim() || null,
        outside: view.outside,
      },
      {
        onSuccess: () => {
          toast(theyOwe ? "Forgiven" : "Let off");
          goBack(back);
        },
        onError: (e) => {
          setProblem(messageOf(e));
        },
      },
    );
  };

  return (
    <>
      {intro}
      <h1 className={form.title}>{theyOwe ? `Forgive ${name}` : `${name} let you off`}</h1>
      <p className={styles.lead}>
        {view.outside
          ? theyOwe
            ? `${name} owes you ${formatMoney(view.owed, grouping)} outside the budget. Letting it go stays outside it.`
            : `You owe ${name} ${formatMoney(view.owed, grouping)} outside the budget. Being let off stays outside it.`
          : theyOwe
            ? `${name} owes you ${formatMoney(view.owed, grouping)}. What you let go counts as spending in its category.`
            : `You owe ${name} ${formatMoney(view.owed, grouping)}. What they let you off counts as earning in its category.`}{" "}
        No money moves.
      </p>
      <form
        className={form.form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <AmountField
          id="forgive-amount"
          label="Amount"
          value={amount}
          onChange={setAmount}
          places={places}
          grouping={grouping}
        />
        {!view.outside && (
          <div className={form.field}>
            <span aria-hidden="true">Category</span>
            <button
              type="button"
              className={form.pick}
              aria-haspopup="dialog"
              aria-label={`Category: ${chosen}`}
              onClick={() => {
                setPicking(true);
              }}
            >
              <span>{chosen}</span>
            </button>
          </div>
        )}
        <label>
          Date
          <input
            type="date"
            value={day}
            onChange={(event) => {
              setDay(event.target.value);
            }}
          />
        </label>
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
          <button type="submit" className={form.primary} disabled={forgive.isPending} aria-busy={forgive.isPending}>
            {theyOwe ? "Forgive" : "Record"}
          </button>
        </div>
      </form>
      {picking && (
        <Picker
          open
          title="Category"
          groups={view.categories}
          value={categoryId}
          onChange={setCategoryId}
          onClose={() => {
            setPicking(false);
          }}
        />
      )}
    </>
  );
}

/** /contacts/:contactId/forgive. */
export function ForgiveForm() {
  const { contactId = "" } = useParams();
  const [search] = useSearchParams();
  const query = useForgiveForm(contactId, search.get("outside") === "1");
  if (query.isError)
    return (
      <LoadError
        error={query.error}
        onRetry={() => void query.refetch()}
        gone={{ what: "contact", to: "/contacts", list: "Contacts" }}
      />
    );
  if (!query.data) return <h1 className="sr-only">Forgive</h1>;
  return <FormBody view={query.data} contactId={contactId} />;
}
