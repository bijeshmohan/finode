// What few entries need, from the "…" menu: the day an account posts its line, when it is not the entry's own (a card
// that posts a day or two later), and the earlier entry this one belongs with (a refund, a reversal), already chosen.
import { Sheet } from "../../components/Sheet";
import type { Row } from "../../components/entries/queries";
import { useRowName } from "./RelatedPicker";
import styles from "./MoreSheet.module.css";

interface PostingRow {
  key: string;
  name: string;
  /** The day it posts: the entry's own unless changed. */
  date: string;
}

interface PostingSheetProps {
  /** The entry's day: a line cannot post before it. */
  date: string;
  postings: PostingRow[];
  onPosting: (key: string, date: string | null) => void;
  onClose: () => void;
}

export function PostingSheet({ date, postings, onPosting, onClose }: PostingSheetProps) {
  return (
    <Sheet open onClose={onClose} title="Posting day">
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
      </div>
      <button type="button" className={styles.done} onClick={onClose}>
        Done
      </button>
    </Sheet>
  );
}

interface RelatedEntrySheetProps {
  related: Row;
  onRemove: () => void;
  onChange: () => void;
  onClose: () => void;
}

/** The entry this one relates to: another one, or none. */
export function RelatedEntrySheet({ related, onRemove, onChange, onClose }: RelatedEntrySheetProps) {
  const nameOf = useRowName();
  return (
    <Sheet open onClose={onClose} title="Related entry">
      <div className={styles.sheet}>
        <div className={styles.line}>
          <span>
            <small>Related to</small>
            <b>{nameOf(related)}</b>
          </span>
          <button type="button" className={styles.link} aria-label="Remove the link" onClick={onRemove}>
            Remove
          </button>
        </div>
        <button type="button" className={`${styles.line} ${styles.wide}`} onClick={onChange}>
          Choose another
        </button>
      </div>
      <button type="button" className={styles.done} onClick={onClose}>
        Done
      </button>
    </Sheet>
  );
}
