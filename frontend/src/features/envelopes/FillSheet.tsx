// Fill envelopes: every open envelope with an amount to put in from Unallocated, and "Same as last fill" per envelope
// and for all. One save writes one fill per envelope with an amount.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useCurrency, useGrouping, usePlaces } from "../../hooks/currency";
import { useToast } from "../../hooks/toast";
import { AmountField } from "../../components/AmountField";
import form from "../../components/Forms.module.css";
import { Sheet } from "../../components/Sheet";
import { tidyAmount } from "../../lib/amount";
import { formatMoney, withCurrency } from "../../lib/money";
import styles from "./Envelopes.module.css";
import { type EnvelopeRow, useFillMany } from "./queries";

interface FillSheetProps {
  open: boolean;
  onClose: () => void;
  envelopes: EnvelopeRow[];
  unallocated: string;
}

export function FillSheet({ open, onClose, envelopes, unallocated }: FillSheetProps) {
  return (
    <Sheet open={open} onClose={onClose} title="Fill envelopes">
      {open && <Body onClose={onClose} envelopes={envelopes} unallocated={unallocated} />}
    </Sheet>
  );
}

function Body({ onClose, envelopes, unallocated }: Omit<FillSheetProps, "open">) {
  const grouping = useGrouping();
  const places = usePlaces();
  const code = useCurrency();
  const toast = useToast();
  const fill = useFillMany();
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const lastFill = (e: EnvelopeRow) => (e.last_kind === "fill" && e.last_amount ? e.last_amount : null);
  const lastFills = envelopes.flatMap((e) => {
    const last = lastFill(e);
    return last === null ? [] : [[e.envelope_id, last] as const];
  });
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <form
      className={form.form}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        setProblem(null);
        const fills = Object.fromEntries(
          Object.entries(amounts)
            .map(([id, text]) => [id, tidyAmount(text, places).replace(/,/g, "")] as const)
            .filter(([, value]) => value !== "" && Number.parseFloat(value) !== 0),
        );
        fill.mutate(fills, {
          onSuccess: () => {
            toast("Envelopes filled");
            onClose();
          },
          onError: (e) => {
            setProblem(messageOf(e));
          },
        });
      }}
    >
      <p className={styles.sub}>Unallocated: {money(unallocated)}</p>
      {lastFills.length > 0 && (
        <button
          type="button"
          className={styles.same}
          onClick={() => {
            setAmounts(Object.fromEntries(lastFills));
          }}
        >
          Same as last fill for all
        </button>
      )}
      <div>
        {envelopes.map((e) => {
          const last = lastFill(e);
          return (
            <div key={e.envelope_id} className={styles.fillRow}>
              <span className={styles.main}>
                <span className={styles.name}>{e.name}</span>
                {last ? (
                  <button
                    type="button"
                    className={styles.same}
                    onClick={() => {
                      setAmounts((now) => ({ ...now, [e.envelope_id]: last }));
                    }}
                  >
                    Same as last fill · {money(last)}
                  </button>
                ) : (
                  <span className={styles.sub}>
                    In it: {e.balance.startsWith("-") ? `−${money(e.balance.slice(1))}` : money(e.balance)}
                  </span>
                )}
              </span>
              <AmountField
                id={`fill-${e.envelope_id}`}
                label={`Fill ${e.name}`}
                value={amounts[e.envelope_id] ?? ""}
                onChange={(text) => {
                  setAmounts((now) => ({ ...now, [e.envelope_id]: text }));
                }}
                places={places}
                grouping={grouping}
              />
            </div>
          );
        })}
      </div>
      {problem && (
        <p className={form.error} role="alert">
          {problem}
        </p>
      )}
      <button type="submit" className={form.primary} disabled={fill.isPending} aria-busy={fill.isPending}>
        Fill envelopes
      </button>
    </form>
  );
}
