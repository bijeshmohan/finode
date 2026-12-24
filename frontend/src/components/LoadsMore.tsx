// The end of a list with more to come: the next part loads by itself before the person gets there, with nothing to tap
// (the owner's choice, 2026-12-24, replacing "Show more" and "Load more"). A button only when that failed.
import { useEffect, useRef } from "react";

import look from "./Page.module.css";
import styles from "./LoadsMore.module.css";

/** How far below the screen the end of the list may be when the next part is asked for: about a screen. */
const AHEAD = "800px";

interface Paged {
  hasNextPage: boolean;
  isFetching: boolean;
  isFetchNextPageError: boolean;
  fetchNextPage: () => Promise<unknown>;
}

export function LoadsMore({ list }: { list: Paged }) {
  const end = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetching, isFetchNextPageError, fetchNextPage } = list;
  // Not while the list is read again after a change: asking for more would call that off and leave deleted entries
  // on the page. Each part that arrives starts a new watch, so a list still short of the screen goes on by itself.
  const ready = hasNextPage && !isFetching && !isFetchNextPageError;

  useEffect(() => {
    const mark = end.current;
    if (!ready || !mark) return;
    const watch = new IntersectionObserver(
      (seen) => {
        if (!seen.some((s) => s.isIntersecting)) return;
        watch.disconnect();
        void fetchNextPage();
      },
      { rootMargin: `0px 0px ${AHEAD} 0px` },
    );
    watch.observe(mark);
    return () => {
      watch.disconnect();
    };
  }, [ready, fetchNextPage]);

  if (!hasNextPage) return null;
  return (
    <div ref={end} className={styles.end}>
      {isFetchNextPageError && !isFetching ? (
        <>
          <p role="alert">Couldn’t load the rest.</p>
          <button type="button" className={look.secondary} onClick={() => void fetchNextPage()}>
            Try again
          </button>
        </>
      ) : (
        <p role="status">Loading…</p>
      )}
    </div>
  );
}
