// A list row's second line as the server says it (services/pages/transaction_rows.row_line): each piece with what joins
// it to the one before, and the icon of the account type or person it names ("Groceries · [card] HDFC Card (+1)").
// The owner's choice, 2026-11-29: https://claude.ai/artifact/PSDymjojSdZqDYMESHr6Qe.
import type { components } from "../api/schema";
import { CategoryIcon } from "./CategoryIcon";
import styles from "./RowLine.module.css";

export type LinePart = components["schemas"]["LinePartRead"];

/** The line as plain text, for where no icons are drawn. */
export function lineText(line: LinePart[]): string {
  return line.map((p) => p.joint + p.text).join("");
}

export function RowLine({ line }: { line: LinePart[] }) {
  return (
    <>
      {line.map((p, i) => (
        <span key={i}>
          {p.joint}
          {p.icon && (
            <span className={styles.icon}>
              <CategoryIcon name={p.icon} size={14} />
            </span>
          )}
          {p.text}
        </span>
      ))}
    </>
  );
}
