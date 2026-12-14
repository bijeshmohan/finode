// The note, with its tags button, and the line of chosen tags under it. Tags are their own
// thing, not words in the note: a # typed in the note stays text. The sheet lists the tags in use, searches them, and
// offers to create a new one; an entry can have at most 10.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { Sheet } from "../../components/Sheet";
import { MAX_TAGS, cleanTag, isTag, tagProblem } from "../../lib/tags";
import styles from "./Form.module.css";

interface NoteProps {
  note: string;
  onNote: (note: string) => void;
  tags: string[];
  onTags: (tags: string[]) => void;
}

export function NoteAndTags({ note, onNote, tags, onTags }: NoteProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.tagsBox}>
      <div className={styles.noteField}>
        <input
          type="text"
          maxLength={200}
          placeholder="Note (optional)"
          aria-label="Note"
          value={note}
          onChange={(event) => {
            onNote(event.target.value);
          }}
        />
        <button
          type="button"
          className={styles.hash}
          aria-label="Tags"
          title="Tags"
          onClick={() => {
            setOpen(true);
          }}
        >
          #
        </button>
      </div>
      {tags.length > 0 && (
        <button
          type="button"
          className={styles.tagsLine}
          aria-label="Change the tags"
          onClick={() => {
            setOpen(true);
          }}
        >
          {tags.map((tag) => (
            <span key={tag}>{tag}</span>
          ))}
        </button>
      )}
      {open && (
        <TagsSheet
          chosen={tags}
          onChange={onTags}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}

export function TagsSheet({
  chosen,
  onChange,
  onClose,
}: {
  chosen: string[];
  onChange: (tags: string[]) => void;
  onClose: () => void;
}) {
  const api = useApi();
  const [search, setSearch] = useState("");
  const inUse = useQuery({ queryKey: ["tags"], queryFn: () => data(api.GET("/api/tags/")) });
  const wanted = cleanTag(search);
  const names = [...new Set([...chosen, ...(inUse.data ?? []).map((t) => t.tag)])];
  const shown = wanted ? names.filter((n) => n.includes(wanted)) : names;
  const full = chosen.length >= MAX_TAGS;
  const toggle = (name: string) => {
    if (chosen.includes(name)) onChange(chosen.filter((n) => n !== name));
    else if (!full) onChange([...chosen, name]);
  };
  const creatable = isTag(search) && !names.includes(wanted);
  const problem = wanted !== "" && !names.includes(wanted) ? tagProblem(search) : null;

  return (
    <Sheet open onClose={onClose} title="Tags">
      <input
        type="search"
        className={styles.search}
        placeholder="Find or create a tag"
        aria-label="Search or create a tag"
        autoComplete="off"
        autoCapitalize="none"
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
        }}
      />
      <ul className={styles.options}>
        {creatable && (
          <li>
            <button
              type="button"
              disabled={full}
              onClick={() => {
                toggle(wanted);
                setSearch("");
              }}
            >
              ＋ Create {wanted}
            </button>
          </li>
        )}
        {shown.map((name) => (
          <li key={name}>
            <button
              type="button"
              aria-pressed={chosen.includes(name)}
              disabled={full && !chosen.includes(name)}
              onClick={() => {
                toggle(name);
              }}
            >
              <span>{name}</span>
              <span className={styles.tick} aria-hidden="true">
                {chosen.includes(name) ? "✓" : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {problem && <p className={styles.muted}>{problem}.</p>}
      {full && <p className={styles.muted}>An entry can have at most {MAX_TAGS} tags.</p>}
      <div className={styles.actions}>
        <button type="button" className={styles.primary} onClick={onClose}>
          Done
        </button>
      </div>
    </Sheet>
  );
}
