// The Add page's tag row (the owner's choice, 2026-12-14): one row of chips, in the entry's Tags row. A search button, then the
// tags on the entry and the ones suggested for it (the payee's usual tags first, then the most recent, from
// /api/tags/suggestions); a tap puts a tag on or takes it off. Search turns the row into a field: matches among the
// person's tags show above it, Create last for a new name, and a name that breaks a rule says why (lib/tags.ts).
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { Icon } from "../../components/Icon";
import { MAX_TAGS, cleanTag, isTag, tagProblem } from "../../lib/tags";
import styles from "./TagRow.module.css";

interface Props {
  tags: string[];
  onTags: (tags: string[]) => void;
  payee: string;
}

export function TagRow({ tags, onTags, payee }: Props) {
  const api = useApi();
  const [searching, setSearching] = useState(false);
  const [typed, setTyped] = useState("");
  const who = payee.trim().toLowerCase();
  const suggested = useQuery({
    queryKey: ["views", "tag-suggestions", who],
    queryFn: () => data(api.GET("/api/tags/suggestions", { params: { query: { payee: who } } })),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });
  const all = useQuery({
    queryKey: ["tags"],
    queryFn: () => data(api.GET("/api/tags/")),
    enabled: searching,
  });
  const full = tags.length >= MAX_TAGS;
  const toggle = (name: string) => {
    if (tags.includes(name)) onTags(tags.filter((t) => t !== name));
    else if (!full) onTags([...tags, name]);
  };
  const chip = (name: string) => {
    const on = tags.includes(name);
    return (
      <button
        key={name}
        type="button"
        className={styles.tag}
        aria-pressed={on}
        disabled={!on && full}
        onClick={() => {
          toggle(name);
        }}
      >
        {on && <Icon name="check" />}
        {name}
      </button>
    );
  };

  if (!searching) {
    const rest = (suggested.data ?? []).filter((name) => !tags.includes(name));
    return (
      <div className={styles.row} role="group" aria-label="Tags">
        <button
          type="button"
          className={styles.search}
          aria-label="Find or add a tag"
          onClick={() => {
            setSearching(true);
          }}
        >
          <Icon name="search" />
        </button>
        {tags.map(chip)}
        {rest.map(chip)}
      </div>
    );
  }

  const wanted = cleanTag(typed);
  const names = [...new Set([...tags, ...(all.data ?? []).map((t) => t.tag), ...(suggested.data ?? [])])];
  const matches = wanted ? names.filter((name) => name.includes(wanted)) : names;
  const problem = tagProblem(typed);
  const creatable = wanted !== "" && !names.includes(wanted);
  const done = () => {
    setSearching(false);
    setTyped("");
  };
  const create = () => {
    if (!isTag(typed) || full) return;
    toggle(wanted);
    setTyped("");
  };
  return (
    <div className={styles.searching}>
      <div className={styles.row} role="group" aria-label="Matching tags">
        {matches.map(chip)}
        {creatable && (
          <button type="button" className={styles.create} disabled={problem !== null || full} onClick={create}>
            <Icon name="plus" />
            Create {wanted}
          </button>
        )}
      </div>
      {creatable && problem && (
        <p className={styles.problem} role="status">
          {problem}
        </p>
      )}
      {full && <p className={styles.problem}>An entry can have at most {MAX_TAGS} tags</p>}
      <label className={styles.field}>
        <Icon name="search" />
        <input
          type="text"
          inputMode="text"
          enterKeyHint="done"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={40}
          // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the search button opens the field to type into it
          autoFocus
          placeholder="Find or create a tag"
          aria-label="Find or create a tag"
          value={typed}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (creatable) create();
              else if (wanted && matches.includes(wanted)) {
                toggle(wanted);
                setTyped("");
              } else done();
            } else if (event.key === "Escape") {
              event.preventDefault();
              done();
            }
          }}
        />
        <button type="button" className={styles.close} aria-label="Close the search" onClick={done}>
          <Icon name="close" />
        </button>
      </label>
    </div>
  );
}
