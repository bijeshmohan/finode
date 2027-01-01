// Splitting an entry's categories or envelopes from its details sheet (2026-12-20, the owner's rule: categories and
// envelopes are unrelated): the editor for one of the two, which takes the place of the details while it is open.
import { useSignedMoney } from "../../hooks/currency";
import {
  useCategoryChoices,
  useSaveCategories,
  useSaveEnvelopes,
  type CategorySplit,
  type EnvelopeSplit,
} from "./queries";
import { useEnvelopes } from "../../api/envelopes";
import { type Choice, Split } from "./Split";

export type Splitting = "categories" | "envelopes";

/** What a split's rows can name: what is open, and what the entry already has, which may be closed by now. */
const withUsed = (open: Choice[], used: Choice[]): Choice[] => [
  ...open,
  ...used.filter((u) => !open.some((o) => o.id === u.id)),
];

/** The editor for one part, with what it can name: the categories of the entry's kind, or the envelopes. */
export function SplitPanel({
  what,
  transactionId,
  categories: c,
  envelopes: e,
  onDone,
}: {
  what: Splitting;
  transactionId: string;
  categories: CategorySplit;
  envelopes: EnvelopeSplit;
  onDone: () => void;
}) {
  const cash = useSignedMoney();
  const kind = c.kind === "income" ? "income" : "expense";
  const categoryChoices = useCategoryChoices(kind, what === "categories");
  const envelopeView = useEnvelopes();
  const saveCategories = useSaveCategories(transactionId);
  const saveEnvelopes = useSaveEnvelopes(transactionId);
  if (what === "categories") {
    if (!categoryChoices.data) return null;
    const choices = withUsed(
      categoryChoices.data.map((x) => ({ id: x.id, name: x.name, icon: x.icon, tint: x.tint })),
      c.parts.map((p) => ({ id: p.category_id, name: p.name, icon: p.icon, tint: p.tint })),
    );
    return (
      <Split
        what="categories"
        total={c.total}
        totalNote={c.kind === "income" ? "came in" : "in all"}
        parts={c.parts.map((p) => ({ id: p.category_id, amount: p.amount }))}
        choices={choices}
        saving={saveCategories.isPending}
        error={saveCategories.error}
        onSave={(parts) => {
          saveCategories.mutate(parts, { onSuccess: onDone });
        }}
        onBack={onDone}
      />
    );
  }
  const view = envelopeView.data;
  if (!view) return null;
  const choice = (x: { envelope_id: string; name: string; balance: string }): Choice => ({
    id: x.envelope_id,
    name: x.name,
    sub: `${cash(x.balance, x.balance.startsWith("-") ? "−" : "")} in it`,
  });
  const choices = withUsed([...view.short, ...view.rows].map(choice), e.parts.map(choice));
  const whole = cash(e.flow, "");
  return (
    <Split
      what="envelopes"
      firstEnvelope={
        e.direction === "in"
          ? `Make one, and the ${whole} goes into it.`
          : `${c.kind === "expense" ? "Make one for what this was spent on" : "Make one"}, and the ${whole} comes out of it.`
      }
      total={e.flow}
      totalNote={e.direction === "out" ? "left the budget" : "came into the budget"}
      parts={e.parts.map((p) => ({ id: p.envelope_id, amount: p.amount }))}
      choices={choices}
      saving={saveEnvelopes.isPending}
      error={saveEnvelopes.error}
      onSave={(parts) => {
        saveEnvelopes.mutate(parts, { onSuccess: onDone });
      }}
      onBack={onDone}
    />
  );
}
