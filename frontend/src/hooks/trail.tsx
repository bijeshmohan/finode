// Going back to where you were (the owner's rule, 2026-12-24): a page's own way back (its back link, saving, closing or
// deleting) returns to the page as it was left, at the same place in its list, like the browser's Back. The router keeps
// a scroll place per step of the history, so the way back must step back over the history, not add a new visit.
import { createContext, type ReactNode, type RefObject, useCallback, useContext, useLayoutEffect, useRef } from "react";
import { type Location, NavigationType, useLocation, useNavigate, useNavigationType } from "react-router";

type Step = Pick<Location, "key" | "pathname" | "search">;

/** The steps of the history since the app opened, and which of them is on screen. */
export interface Trail {
  steps: Step[];
  at: number;
}

/** The trail after a navigation that landed on `step`. */
export function follow({ steps, at }: Trail, step: Step, how: NavigationType): Trail {
  const known = steps.findIndex((s) => s.key === step.key);
  if (known >= 0) return { steps, at: known };
  if (steps.length === 0 || how === NavigationType.Pop) return { steps: [step], at: 0 }; // from before a reload
  const before = steps.slice(0, how === NavigationType.Replace ? at : at + 1);
  return { steps: [...before, step], at: before.length };
}

/** How many steps back the last visit to `to` is (−2), or null when there was none. An address with no filters of its
 * own also means the page as it was filtered then. */
export function stepsBackTo({ steps, at }: Trail, to: string): number | null {
  const before = steps.slice(0, at);
  let index = before.findLastIndex((s) => s.pathname + s.search === to);
  if (index < 0 && !to.includes("?")) {
    index = before.findLastIndex((s) => s.pathname === to && !new URLSearchParams(s.search).has("open"));
  }
  return index < 0 ? null : index - at;
}

const TrailContext = createContext<RefObject<Trail> | null>(null);

export function TrailProvider({ children }: { children: ReactNode }) {
  const trail = useRef<Trail>({ steps: [], at: 0 });
  const { key, pathname, search } = useLocation();
  const how = useNavigationType();
  useLayoutEffect(() => {
    trail.current = follow(trail.current, { key, pathname, search }, how);
  }, [key, pathname, search, how]);
  return <TrailContext.Provider value={trail}>{children}</TrailContext.Provider>;
}

/** Goes back to `to` as it was left; opened anew, in this page's place, when it was not visited before. */
export function useGoBack(): (to: string) => void {
  const trail = useContext(TrailContext);
  const navigate = useNavigate();
  return useCallback(
    (to: string) => {
      const steps = trail && stepsBackTo(trail.current, to);
      if (steps === null) void navigate(to, { replace: true });
      else void navigate(steps);
    },
    [trail, navigate],
  );
}
