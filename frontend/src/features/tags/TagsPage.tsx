// The Tags page, one of the main pages (2026-12-23): every tag with how many entries carry it, most used first; a tag opens its sheet.
import { useState } from "react";

import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import { type Tag, useTags } from "./queries";
import { TagSheet } from "./TagSheet";
import styles from "./Tags.module.css";

export function TagsPage() {
  const query = useTags();
  const [open, setOpen] = useState<Tag | null>(null);
  const tags = query.data;
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <InBar>
        <h1>Tags</h1>
      </InBar>
      {!tags && <Skeleton hero={false} />}
      {tags &&
        (tags.length > 0 ? (
          <div className={styles.tile} data-list-card="">
            {tags.map((t) => (
              <button
                key={t.tag}
                type="button"
                className={styles.row}
                onClick={() => {
                  setOpen(t);
                }}
              >
                <span className={styles.name}>{t.tag}</span>
                <span className={styles.count}>{t.uses}</span>
              </button>
            ))}
          </div>
        ) : (
          <EmptyState
            icon="hash"
            title="No tags yet"
            action={
              <EmptyAction to="/transactions/new" quiet>
                Record a transaction
              </EmptyAction>
            }
          >
            Tags group transactions across categories, such as goa-trip or reimbursable. Add them as you record.
          </EmptyState>
        ))}
      {open && tags && (
        <TagSheet
          tag={open}
          others={tags.filter((t) => t.tag !== open.tag).map((t) => t.tag)}
          onClose={() => {
            setOpen(null);
          }}
        />
      )}
    </>
  );
}
