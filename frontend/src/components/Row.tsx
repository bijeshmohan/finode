// The shared list row: a name, a quiet second line, a figure at the right.
// Green only for money in; red only for a real negative; grey for a move between one's own accounts; everything else is
// plain ink. The figure comes with its sign, if it has one (SignedAmount).
import type { ReactNode } from "react";
import { Link } from "react-router";

import { CategoryGlyph, CategoryIconTile } from "./CategoryIcon";
import styles from "./Row.module.css";

type FigureTone = "in" | "out" | "plain" | "quiet";

interface RowProps {
  title: ReactNode;
  /** The quiet second line; a row has two lines at most, so every row's icon tile sits the same way. */
  detail?: ReactNode;
  figure?: ReactNode;
  figureTone?: FigureTone;
  to?: string;
  onClick?: () => void;
  /** The icon the row leads with (a category's, or the server's mark for the entry), quiet, before the name. */
  icon?: string | undefined;
  /** The colour picked for the category the row leads with; none: the icon's own. */
  tint?: string | null | undefined;
  /** The icon bare, without its tile: an entry in a day card (2026-12-13). */
  bare?: boolean;
}

export function Row({ title, detail, figure, figureTone = "plain", to, onClick, icon, tint, bare = false }: RowProps) {
  const toneClass = figureTone === "plain" ? "" : styles[figureTone];
  const content = (
    <>
      {icon !== undefined &&
        (bare ? <CategoryGlyph name={icon} tint={tint} /> : <CategoryIconTile name={icon} tint={tint} />)}
      <span className={styles.main}>
        <span className={styles.title}>{title}</span>
        {detail !== undefined && <span className={styles.sub}>{detail}</span>}
      </span>
      {figure !== undefined && <span className={`${styles.figure} ${toneClass}`.trim()}>{figure}</span>}
    </>
  );
  if (to !== undefined)
    return (
      <Link to={to} className={styles.row}>
        {content}
      </Link>
    );
  if (onClick)
    return (
      <button type="button" className={styles.row} onClick={onClick}>
        {content}
      </button>
    );
  return <div className={styles.row}>{content}</div>;
}
