// Relating an entry to an earlier one (a refund, a reversal): the sheet that finds the earlier entry (opened from
// More, MoreSheet.tsx, which names it).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { useGrouping } from "../../hooks/currency";
import { lineText } from "../../components/RowLine";
import { Sheet } from "../../components/Sheet";
import { formatMoney } from "../../lib/money";
import type { Row } from "../../components/entries/queries";
import styles from "../../components/lines/Form.module.css";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function dayMonth(iso: string): string {
  const [, month = "1", day = "1"] = iso.split("-");
  /* v8 ignore next -- @preserve: the server's days are real ones */
  return `${day.padStart(2, "0")} ${MONTHS[Number(month) - 1] ?? ""}`;
}

/** An entry named in one line: "Zepto · 02 Nov · 450". */
export function useRowName(): (row: Row) => string {
  const grouping = useGrouping();
  return (row) => `${row.title} · ${dayMonth(row.date)} · ${formatMoney(row.amount, grouping)}`;
}

export function RelatedSheet({
  exclude,
  onClose,
  onPick,
}: {
  exclude?: string | undefined;
  onClose: () => void;
  onPick: (row: Row) => void;
}) {
  const api = useApi();
  const grouping = useGrouping();
  const [q, setQ] = useState("");
  const found = useQuery({
    queryKey: ["related-entries", q.trim(), exclude ?? ""],
    queryFn: () =>
      data(
        api.GET("/api/views/related-entries", {
          params: { query: { q: q.trim(), ...(exclude ? { exclude } : {}) } },
        }),
      ),
  });
  return (
    <Sheet open onClose={onClose} title="Related to…">
      <input
        type="search"
        className={styles.search}
        placeholder="Search payee, note or account"
        aria-label="Search transactions"
        autoComplete="off"
        value={q}
        onChange={(event) => {
          setQ(event.target.value);
        }}
      />
      <ul className={styles.options}>
        {found.data?.length === 0 && (
          <li className={styles.muted}>{q.trim() ? "Nothing matches." : "No earlier transactions."}</li>
        )}
        {found.data?.map((row) => (
          <li key={row.id}>
            <button
              type="button"
              onClick={() => {
                onPick(row);
              }}
            >
              <span>
                {row.title}
                <small className={styles.muted}>
                  {dayMonth(row.date)} {row.date.slice(0, 4)} · {lineText(row.line)}
                </small>
              </span>
              <span className={row.kind === "income" ? styles.income : undefined}>
                {row.kind === "income" ? "+" : ""}
                {formatMoney(row.amount, grouping)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Sheet>
  );
}
