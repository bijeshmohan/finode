// Scrolling, as far as jsdom goes: it lays nothing out, so a test says when the end of a list comes near the screen.
import { act } from "@testing-library/react";
import { vi } from "vitest";

/** Stands in for the browser's IntersectionObserver; `reachEnd` brings whatever is watched into view. */
export function scrolling() {
  const watched = new Set<() => void>();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      private readonly seen: () => void;
      constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
        this.seen = () => {
          callback([{ isIntersecting: true }]);
        };
      }
      observe() {
        watched.add(this.seen);
      }
      disconnect() {
        watched.delete(this.seen);
      }
    },
  );
  return {
    watching: () => watched.size > 0,
    reachEnd: () => {
      act(() => {
        for (const seen of [...watched]) seen();
      });
    },
  };
}
