// A category's icon, drawn from category-icons.json (copied from Lucide; the server's list of names is
// backend/finode/category_icons.py, held equal by a test). Which icon a row leads with is the server's to say.
import type { ReactNode } from "react";

import set from "@shared/icons/category-icons.json";
import styles from "./CategoryIcon.module.css";

const paths: Record<string, string> = set.paths;
const tints: Record<string, string> = set.tints;

/** The soft tint an icon's tile takes (category-icons.json's `tints`; the phones read the same file): slate for the
 * system marks and for a name this build does not know. */
export function iconTint(name: string): string {
  return tints[name] ?? "slate";
}

/** Each account type's icon, for the one screen that shows a type without a view naming it (Settings' order of
 * types); the server's copy is services/ledger/account_types.TYPE_ICONS, held equal by a test. */
export const accountTypeIcons = set.types;

/** The groups the icon picker shows, in order. */
export const categoryIconGroups: { name: string; icons: string[] }[] = set.groups;

/** An icon's name in words, for a screen reader: "shopping-cart" → "shopping cart". */
export function iconLabel(name: string): string {
  return name.replace(/-/g, " ");
}

/** Decorative: the category's name is always beside it. A name this build does not know draws the generic tag. */
export function CategoryIcon({ name, size = 20 }: { name: string; size?: 14 | 16 | 20 | 22 | 24 | 28 }) {
  const known = name in paths;
  /* v8 ignore next -- @preserve: the set always has the tag */
  const drawing = paths[known ? name : "tag"] ?? "";
  return (
    <svg
      className={styles.icon}
      data-icon={known ? name : "tag"}
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      // Our own fixed markup from category-icons.json, never anything a person typed.
      dangerouslySetInnerHTML={{ __html: drawing }}
    />
  );
}

/** The circle a list row leads with: 44px (--tile), centred on the row's text (2026-11-29, option A of
 * https://claude.ai/artifact/XKCsATyEgYMPap7giequBM; round and tinted since 2026-12-12). `dashed` for the line that adds one
 * more. */
export function IconTile({ children, dashed = false, tint }: { children: ReactNode; dashed?: boolean; tint?: string }) {
  const tinted = tint === undefined ? undefined : (styles as Readonly<Record<string, string | undefined>>)[tint];
  const classes = [styles.tile, dashed ? styles.dashed : tinted].filter(Boolean).join(" ");
  return (
    <span className={classes} data-icon-tile="" data-tint={dashed ? undefined : (tint ?? "slate")}>
      {children}
    </span>
  );
}

/** A category's icon in its tile, so every list draws it the same way (Home, Transactions, Categories, Budgets). The
 * colour is the one the person picked for the category (`tint`, from the server), else the icon's own (2026-12-13). */
export function CategoryIconTile({ name, tint }: { name: string; tint?: string | null | undefined }) {
  return (
    <IconTile tint={tint ?? iconTint(name)}>
      <CategoryIcon name={name} size={24} />
    </IconTile>
  );
}

/** A category's icon on its own, in its tint's deep shade and with nothing behind it: how an entry leads in a day card
 * (the owner's choice, 2026-12-13, direction B of project files txn-list/: the card already holds the rows together, so
 * a tile behind every icon only added noise). */
export function CategoryGlyph({ name, tint }: { name: string; tint?: string | null | undefined }) {
  const colour = (styles as Readonly<Record<string, string | undefined>>)[`${tint ?? iconTint(name)}Ink`];
  return (
    <span className={[styles.glyph, colour].filter(Boolean).join(" ")} data-icon-glyph="">
      <CategoryIcon name={name} size={22} />
    </span>
  );
}
