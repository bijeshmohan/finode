// What few entries need, behind the More chip: the day an account posts its line, when it is not the entry's own (a
// card that posts a day or two later), and the earlier entry this one belongs with (a refund, a reversal).
import { useState } from "react";

import { Sheet } from "../../components/Sheet";
import type { Row } from "../transactions/queries";
import { RelatedSheet, useRowName } from "./RelatedPicker";
import styles from "./MoreSheet.module.css";

export interface PostingRow {
  key: string;
  name: string;
  /** The day it posts: the entry's own unless changed. */
  date: string;
}

interface MoreSheetProps {
  /** The entry's day: a line cannot post before it. */
  date: string;
  postings: PostingRow[];
  onPosting: (key: string, date: string | null) => void;
  related: Row | null;
  onRelated: (row: Row | null) => void;
  /** The entry being edited: never related to itself. */
  exclude?: string | undefined;
  onClose: () => void;
}

export function MoreSheet({ date, postings, onPosting, related, onRelated, exclude, onClose }: MoreSheetProps) {
  const nameOf = useRowName();
  const [finding, setFinding] = useState(false);
  if (finding) {
    return (
      <RelatedSheet
        exclude={exclude}
        onClose={() => {
          setFinding(false);
        }}
        onPick={(row) => {
          onRelated(row);
          setFinding(false);
        }}
      />
    );
  }
  return (
    <Sheet open onClose={onClose} title="More">
      <div className={styles.sheet}>
        {postings.map((row) => (
          <label key={row.key} className={styles.line}>
            <span>{`${row.name} posts it on`}</span>
            <input
              type="date"
              min={date}
              value={row.date}
              onChange={(event) => {
                const day = event.target.value;
                onPosting(row.key, day === "" || day === date ? null : day);
              }}
            />
          </label>
        ))}
        {related ? (
          <div className={styles.line}>
            <span>
              <small>Related to</small>
              <b>{nameOf(related)}</b>
            </span>
            <button
              type="button"
              className={styles.link}
              aria-label="Remove the link"
              onClick={() => {
                onRelated(null);
              }}
            >
              Remove
            </button>
          </div>
        ) : (
          <button
            type="button"
            className={`${styles.line} ${styles.wide}`}
            onClick={() => {
              setFinding(true);
            }}
          >
            Related to an earlier entry
          </button>
        )}
      </div>
      <button type="button" className={styles.done} onClick={onClose}>
        Done
      </button>
    </Sheet>
  );
}
