// What an income's Split would do, as typed so far: the server's own figures, or
// why it cannot be saved yet.
import { messageOf } from "../../api/messages";
import { useGrouping } from "../../hooks/currency";
import { formatMoney } from "../../lib/money";
import { type SharePreviewAsk, useSharePreview } from "./queries";
import styles from "./ShareEditor.module.css";

export function SharePreview({ ask }: { ask: SharePreviewAsk | null }) {
  const grouping = useGrouping();
  const preview = useSharePreview(ask);
  const money = (value: string) => formatMoney(value, grouping);
  const income = preview.data?.income;
  return (
    <div className={styles.preview} aria-live="polite">
      {ask !== null && preview.isError && <p className={styles.error}>{messageOf(preview.error)}</p>}
      {ask !== null && !preview.isError && income && (
        <>
          <p className={styles.previewHead}>After this</p>
          <ul className={styles.previewList}>
            <li>
              <span>Your income</span>
              <b className={styles.income}>{money(income.your_income)}</b>
            </li>
            {income.theirs.map((p) => (
              <li key={`theirs-${p.contact_id}`}>
                <span>
                  {p.name} <span className={styles.muted}>(you hold it for them)</span>
                </span>
                <b className={styles.out}>{money(p.amount)}</b>
              </li>
            ))}
            {income.received_by.map((p) => (
              <li key={`got-${p.contact_id}`}>
                <span>{p.name} owes you</span>
                <b className={styles.income}>{money(p.amount)}</b>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
