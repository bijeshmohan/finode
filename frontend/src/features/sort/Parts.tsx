// An entry's two parts on its details sheet (2026-12-20, the owner's rule: categories and envelopes are unrelated):
// Categories, what the money was for, adding up to the expense or income; Envelopes, which part of the budget paid, up
// to what crossed its edge. What is not split waits: "No category yet", "Not in an envelope". Split opens the editor.
import { useSignedMoney } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import rows from "../../components/Rows.module.css";
import { positive } from "../../lib/split";
import {
  useCategoryChoices,
  useSaveCategories,
  useSaveEnvelopes,
  type CategorySplit,
  type EnvelopeSplit,
} from "./queries";
import { useEnvelopes } from "../envelopes/queries";
import { type Choice, Split } from "./Split";
import styles from "./Sort.module.css";

export type Splitting = "categories" | "envelopes";

interface PartsProps {
  categories: CategorySplit;
  envelopes: EnvelopeSplit;
  /** On a bill shared with people: your own share, the only part the two split. */
  yours?: string | null;
  onSplit: (what: Splitting) => void;
}

function Line({
  icon,
  tint,
  name,
  amount,
}: {
  /** A category's icon; an envelope has none (2026-12-23). */
  icon?: string;
  tint?: string | null | undefined;
  name: string;
  amount: string;
}) {
  const cash = useSignedMoney();
  return (
    <div className={rows.row}>
      {icon !== undefined && <CategoryIconTile name={icon} tint={tint} />}
      <span className={rows.main}>
        <span className={rows.name}>{name}</span>
      </span>
      <span className={rows.amount}>{cash(amount, "")}</span>
    </div>
  );
}

function Rest({ label, amount, icon }: { label: string; amount: string; icon?: string }) {
  const cash = useSignedMoney();
  return (
    <div className={`${rows.row} ${styles.rest}`}>
      {icon !== undefined && <CategoryIconTile name={icon} />}
      <span className={rows.main}>
        <span>{label}</span>
      </span>
      <span className={rows.amount}>{cash(amount, "")}</span>
    </div>
  );
}

export function Parts({ categories: c, envelopes: e, yours = null, onSplit }: PartsProps) {
  const cash = useSignedMoney();
  const of = yours === null ? "" : ` · your ${cash(yours, "")}`;
  return (
    <>
      {c.kind !== "none" && (
        <section className={styles.part} aria-label="Categories">
          <div className={styles.partHead}>
            <h3>Categories{of}</h3>
            {c.editable && (
              <button
                type="button"
                className={styles.link}
                onClick={() => {
                  onSplit("categories");
                }}
              >
                Split
              </button>
            )}
          </div>
          <div className={rows.tile}>
            {c.parts.map((p) => (
              <Line key={p.category_id} icon={p.icon} tint={p.tint} name={p.name} amount={p.amount} />
            ))}
            {positive(c.left) && <Rest label="No category yet" icon="circle-dashed" amount={c.left} />}
          </div>
          {!c.editable && c.reason && <p className={styles.note}>{c.reason}</p>}
        </section>
      )}
      {e.direction !== "none" && (
        <section className={styles.part} aria-label="Envelopes">
          <div className={styles.partHead}>
            <h3>Envelopes{of}</h3>
            <button
              type="button"
              className={styles.link}
              onClick={() => {
                onSplit("envelopes");
              }}
            >
              Split
            </button>
          </div>
          <div className={rows.tile}>
            {e.parts.map((p) => (
              <Line key={p.envelope_id} name={p.name} amount={p.amount} />
            ))}
            {positive(e.left) && (
              <Rest label={e.direction === "out" ? "Not in an envelope" : "Back in Unallocated"} amount={e.left} />
            )}
          </div>
        </section>
      )}
    </>
  );
}

/** The editor for one part, with what it can name: open categories of the entry's kind, or every open envelope. */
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
    const choices: Choice[] = (categoryChoices.data ?? []).map((x) => ({
      id: x.id,
      name: x.name,
      icon: x.icon,
      tint: x.tint,
    }));
    if (!categoryChoices.data) return null;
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
  const choices: Choice[] = [...view.short, ...view.rows].map((x) => ({
    id: x.envelope_id,
    name: x.name,
    sub: `${cash(x.balance, x.balance.startsWith("-") ? "−" : "")} in it`,
  }));
  return (
    <Split
      what="envelopes"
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
