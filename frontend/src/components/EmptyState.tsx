// What a page with nothing to show says (docs/developer/reference/ui-look.md, "Empty screens"): a symbol, a short title,
// one sentence and at most one button. A first time leads with the filled button; a month or a filter with nothing in it
// has a quiet one that leads to where there is something; good news has none. Under an account's or an
// envelope's card it is `compact`; any other section of a page that shows more keeps one short line instead.
import type { ReactNode } from "react";
import { Link } from "react-router";

import { CategoryIcon } from "./CategoryIcon";
import styles from "./EmptyState.module.css";
import { Icon, type IconName } from "./Icon";

interface EmptyStateProps {
  /** One of the app's icons, or the icon of a category or an account type (`category`). */
  icon: IconName | { category: string };
  title: string;
  /** The sentence under the title. */
  children?: ReactNode;
  /** Suggestions, between the sentence and the button. */
  ideas?: ReactNode;
  action?: ReactNode;
  /** In a sheet: as tall as what it says. */
  compact?: boolean;
}

export function EmptyState({ icon, title, children, ideas, action, compact = false }: EmptyStateProps) {
  return (
    <div className={compact ? `${styles.empty} ${styles.compact}` : styles.empty}>
      <span className={styles.mark} aria-hidden="true">
        {typeof icon === "string" ? <Icon name={icon} /> : <CategoryIcon name={icon.category} size={28} />}
      </span>
      <h2 className={styles.title}>{title}</h2>
      {children !== undefined && <p className={styles.text}>{children}</p>}
      {ideas}
      {action}
    </div>
  );
}

/** The one button of an empty page: it goes to an address, or does something here. */
export function EmptyAction({
  to,
  onClick,
  quiet = false,
  children,
}: {
  to?: string;
  onClick?: () => void;
  quiet?: boolean;
  children: ReactNode;
}) {
  const look = `${styles.action} ${quiet ? styles.quiet : styles.filled}`;
  if (to !== undefined)
    return (
      <Link className={look} to={to}>
        {children}
      </Link>
    );
  return (
    <button type="button" className={look} onClick={onClick}>
      {children}
    </button>
  );
}
