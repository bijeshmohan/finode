// The top bar's left side belongs to the page (option B of https://claude.ai/artifact/3K1JhtWgR85CTmKz8bj2kw, the
// owner's choice, 2026-12-01): a main page puts its title there (and its round "+", where it has one), a page opened
// from another puts its back link there. The layout gives the slot; a page fills it with <InBar>. A page's own "…"
// menu goes on the right, before the bell, with <InBarActions> (the owner's choice, 2026-12-10: the name below gets
// the whole width). Outside the layout (a test rendering one page) both draw in place.
import { createContext, type ReactNode, useContext } from "react";
import { createPortal } from "react-dom";

interface Slots {
  // null: the layout's bar is not mounted yet.
  left: HTMLElement | null;
  right: HTMLElement | null;
}

// undefined: no layout around the page.
const SlotContext = createContext<Slots | undefined>(undefined);

export function BarSlotProvider({
  slot,
  actions,
  children,
}: {
  slot: HTMLElement | null;
  actions: HTMLElement | null;
  children: ReactNode;
}) {
  return <SlotContext.Provider value={{ left: slot, right: actions }}>{children}</SlotContext.Provider>;
}

function Portal({ side, children }: { side: keyof Slots; children: ReactNode }) {
  const slots = useContext(SlotContext);
  if (slots === undefined) return <>{children}</>;
  const target = slots[side];
  if (target === null) return null;
  return createPortal(children, target);
}

/** What a page shows on the left of the top bar. */
export function InBar({ children }: { children: ReactNode }) {
  return <Portal side="left">{children}</Portal>;
}

/** A page's own actions on the right of the top bar (its "…" menu). */
export function InBarActions({ children }: { children: ReactNode }) {
  return <Portal side="right">{children}</Portal>;
}
