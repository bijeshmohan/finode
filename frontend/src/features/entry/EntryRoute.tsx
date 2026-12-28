// The Add and Edit addresses: /transactions/new (blank, or ?account=, ?category=, ?repeat=, ?related=, ?pay=&amount=,
// ?move=&with=, ?mode=split&with=, and ?kind= from the + sheet) and /transactions/:id/edit, each with an optional ?back=. Loads where the form starts and opens it.
import { Navigate, useParams, useSearchParams } from "react-router";

import { LoadError } from "../../components/LoadError";
import { EntryScreen } from "./EntryScreen";
import { type FormQuery, useEntryForm } from "./queries";

const STARTS = [
  "account",
  "category",
  "repeat",
  "related",
  "pay",
  "amount",
  "move",
  "with",
  "mode",
  "outside",
] as const;

export function EntryRoute() {
  const { transactionId } = useParams();
  const [params] = useSearchParams();
  const query: FormQuery = transactionId ? { transaction_id: transactionId } : {};
  if (!transactionId) {
    for (const key of STARTS) {
      const value = params.get(key);
      if (value) Object.assign(query, { [key]: value });
    }
  }
  const form = useEntryForm(query);
  const back = params.get("back");
  // The kind chosen on the + sheet (?kind=); the server's form says where the entry starts.
  const asked = params.get("kind");
  const startKind =
    !transactionId && (asked === "expense" || asked === "income" || asked === "transfer") ? asked : null;

  if (form.isError)
    return (
      <LoadError
        error={form.error}
        onRetry={() => void form.refetch()}
        gone={{ what: "transaction", to: "/transactions", list: "Transactions" }}
      />
    );
  if (!form.data) return <h1 className="sr-only">{transactionId ? "Edit transaction" : "New transaction"}</h1>;
  if (form.data.contact_page) return <Navigate to={`/contacts/${form.data.contact_page}`} replace />;
  return (
    <EntryScreen
      // A different entry (or a different way of starting one) is a fresh form.
      key={JSON.stringify(query)}
      form={form.data}
      {...(transactionId ? { transactionId } : {})}
      back={back}
      startKind={startKind}
    />
  );
}
