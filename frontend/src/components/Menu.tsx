// The "…" menu of an account's, a category's or a contact's page (details.menu, in the top bar: TopBar's InBarActions)
// and the "i" beside its name (details.note-info). The menu opens under the bar, the note under the title; the page keeps
// which one is open, so opening one closes the other.
import type { ReactNode } from "react";

import { Icon } from "./Icon";
import styles from "./Menu.module.css";

export type HeroOpen = "menu" | "info" | null;

interface HeldProps {
  open: boolean;
  onToggle: (open: boolean) => void;
}

export function Menu({ open, onToggle, children }: HeldProps & { children: ReactNode }) {
  return (
    <details
      className={styles.holder}
      open={open}
      onToggle={(event) => {
        if (event.currentTarget.open !== open) onToggle(event.currentTarget.open);
      }}
    >
      <summary className={styles.circ} title="More" aria-label="More actions">
        <Icon name="more" />
      </summary>
      <div className={styles.panel}>{children}</div>
    </details>
  );
}

export function InfoNote({ open, onToggle, label, text }: HeldProps & { label: string; text: string }) {
  return (
    <details
      className={styles.holder}
      open={open}
      onToggle={(event) => {
        /* v8 ignore else -- @preserve: it only tells of a change */
        if (event.currentTarget.open !== open) onToggle(event.currentTarget.open);
      }}
    >
      <summary className={styles.info} title={label} aria-label={label}>
        <Icon name="info" />
      </summary>
      <div className={`${styles.panel} ${styles.infoPanel}`}>
        <p className={styles.note}>{text}</p>
      </div>
    </details>
  );
}

/** A quiet line inside the menu (what closing or deleting does). */
export function MenuNote({ children }: { children: ReactNode }) {
  return <p className={styles.note}>{children}</p>;
}

export const menuStyles = styles;
