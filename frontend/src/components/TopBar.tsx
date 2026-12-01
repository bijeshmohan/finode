// The top bar's left side belongs to the page (option B of https://claude.ai/artifact/3K1JhtWgR85CTmKz8bj2kw, the
// owner's choice, 2026-12-01): a main page puts its title there (and its round "+", where it has one), a page opened
// from another puts its back link there. The layout gives the slot; a page fills it with <InBar>. Outside the layout
// (a test rendering one page) <InBar> draws in place.
import { createContext, type ReactNode, useContext } from "react";
import { createPortal } from "react-dom";

// undefined: no layout around the page; null: the layout's bar is not mounted yet.
const SlotContext = createContext<HTMLElement | null | undefined>(undefined);

export function BarSlotProvider({ slot, children }: { slot: HTMLElement | null; children: ReactNode }) {
  return <SlotContext.Provider value={slot}>{children}</SlotContext.Provider>;
}

/** What a page shows on the left of the top bar. */
export function InBar({ children }: { children: ReactNode }) {
  const slot = useContext(SlotContext);
  if (slot === undefined) return <>{children}</>;
  if (slot === null) return null;
  return createPortal(children, slot);
}
