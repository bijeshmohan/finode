// Shared bills linked people sent you: the list of those waiting for your answer, and the form that accepts one into
// your own books (your category, and your account when you paid some of it) or declines it, quietly. What a bill
// says in your terms (your share, what you paid, who owes whom) is the server's.
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useGrouping } from "../../app/currency";
import { useToday } from "../../app/session";
import { useToast } from "../../app/toast";
import form from "../../components/Forms.module.css";
import { Icon } from "../../components/Icon";
import { Picker } from "../../components/lines/Picker";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import rows from "../../components/Rows.module.css";
import { friendlyDate } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import styles from "./People.module.css";
import { type ProposalFormView, type ProposalRead, useAnswerBill, useProposalForm, useWaitingBills } from "./queries";

/** One waiting bill as a row: what it was, who sent it and when, and your share. */
export function BillRow({ bill }: { bill: ProposalRead }) {
  const today = useToday();
  const grouping = useGrouping();
  return (
    <Link className={rows.row} to={`/people/bills/${bill.id}`}>
      <span className={rows.main}>
        <span className={rows.name}>{bill.description}</span>
        <span className={rows.rowSub}>
          From {bill.from_name} · {friendlyDate(bill.date, today)}
        </span>
      </span>
      <span className={rows.amount}>{formatMoney(bill.share, grouping)}</span>
    </Link>
  );
}

/** /people/bills. */
export function WaitingBillsPage() {
  const query = useWaitingBills();
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  const bills = query.data;
  return (
    <>
      <InBar>
        <Link className={look.back} to="/people">
          <Icon name="back" />
          People
        </Link>
      </InBar>
      <div className={look.pageHead}>
        <h1>Shared with you</h1>
      </div>
      {bills &&
        (bills.length > 0 ? (
          <div className={rows.tile} data-list-card="">
            {bills.map((b) => (
              <BillRow key={b.id} bill={b} />
            ))}
          </div>
        ) : (
          <div className={look.empty}>
            <p>Nothing is waiting for you.</p>
          </div>
        ))}
    </>
  );
}

function owedLine(bill: ProposalRead, money: (value: string) => string): string {
  if (sameAmount(bill.owed, "0")) return "Nothing is owed between you.";
  return positive(bill.owed)
    ? `You'll owe ${bill.contact_name} ${money(bill.owed)}.`
    : `${bill.contact_name} will owe you ${money(bill.owed.replace("-", ""))}.`;
}

function BillForm({ proposalId, view }: { proposalId: string; view: ProposalFormView }) {
  const today = useToday();
  const grouping = useGrouping();
  const toast = useToast();
  const navigate = useNavigate();
  const answer = useAnswerBill(proposalId);
  const bill = view.proposal;
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [accountId, setAccountId] = useState<string | null>(null);
  const [picking, setPicking] = useState<"category" | "account" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const money = (value: string) => formatMoney(value, grouping);
  const paid = !sameAmount(bill.paid, "0");
  const label = (groups: ProposalFormView["categories"], id: string | null) =>
    groups.flatMap((g) => g.options).find((o) => o.id === id)?.label ?? "Choose…";
  const back = `/people/${bill.contact_id}`;
  const done = (said: string) => {
    toast(said);
    void navigate(back, { replace: true });
  };
  const fail = (e: unknown) => {
    setProblem(messageOf(e));
  };

  const accept = () => {
    setProblem(null);
    if (!categoryId) {
      setProblem("choose a category!");
      return;
    }
    if (paid && !accountId) {
      setProblem("choose the account you paid from!");
      return;
    }
    answer.mutate(
      { accept: true, category_id: categoryId, account_id: paid ? accountId : null },
      {
        onSuccess: () => {
          done("Added to your books");
        },
        onError: fail,
      },
    );
  };

  return (
    <>
      <InBar>
        <Link className={look.back} to={back}>
          <Icon name="back" />
          {bill.contact_name}
        </Link>
      </InBar>
      <h1 className={form.title}>{bill.description}</h1>
      <p className={styles.lead}>
        {friendlyDate(bill.date, today)}: {bill.from_name} shared a bill of {money(bill.total_amount)} with you. Your
        share is {money(bill.share)}
        {paid ? ` and you paid ${money(bill.paid)} of it` : ""}. {owedLine(bill, money)} Accepting adds it to your own
        books; {bill.from_name} sees nothing in them.
      </p>
      <form
        className={form.form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          accept();
        }}
      >
        <div className={form.field}>
          <span aria-hidden="true">Category</span>
          <button
            type="button"
            className={form.pick}
            aria-haspopup="dialog"
            aria-label={`Category: ${label(view.categories, categoryId)}`}
            onClick={() => {
              setPicking("category");
            }}
          >
            <span>{label(view.categories, categoryId)}</span>
          </button>
        </div>
        {paid && (
          <div className={form.field}>
            <span aria-hidden="true">Paid from</span>
            <button
              type="button"
              className={form.pick}
              aria-haspopup="dialog"
              aria-label={`Paid from: ${label(view.accounts, accountId)}`}
              onClick={() => {
                setPicking("account");
              }}
            >
              <span>{label(view.accounts, accountId)}</span>
            </button>
          </div>
        )}
        {problem && (
          <p className={form.error} role="alert">
            {problem}
          </p>
        )}
        <div>
          <button type="submit" className={form.primary} disabled={answer.isPending} aria-busy={answer.isPending}>
            Accept
          </button>
        </div>
      </form>
      <p className={look.toggle}>
        <button
          type="button"
          className={look.linkButton}
          disabled={answer.isPending}
          onClick={() => {
            setProblem(null);
            answer.mutate(
              { accept: false },
              {
                onSuccess: () => {
                  done("Declined");
                },
                onError: fail,
              },
            );
          }}
        >
          No, thanks
        </button>
      </p>
      {picking && (
        <Picker
          open
          title={picking === "category" ? "Category" : "Paid from"}
          groups={picking === "category" ? view.categories : view.accounts}
          value={picking === "category" ? categoryId : accountId}
          onChange={picking === "category" ? setCategoryId : setAccountId}
          onClose={() => {
            setPicking(null);
          }}
        />
      )}
    </>
  );
}

/** /people/bills/:proposalId. */
export function AcceptBillPage() {
  const { proposalId = "" } = useParams();
  const query = useProposalForm(proposalId);
  if (query.isError) {
    return (
      <>
        <h1 className={form.title}>Shared bill</h1>
        <p className={styles.lead} role="alert">
          {messageOf(query.error)}
        </p>
        <p>
          <Link to="/people">Go to People</Link>
        </p>
      </>
    );
  }
  if (!query.data) return <h1 className="sr-only">Shared bill</h1>;
  return <BillForm proposalId={proposalId} view={query.data} />;
}
