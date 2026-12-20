// The Colour field of the category form (2026-12-13, the owner's choice): the chosen icon drawn in each of the eight
// tints, after "Automatic" (the icon's own colour, what every category had before). A radio group the arrow keys move
// through, like the switchers (Chips).
import { type KeyboardEvent, useRef } from "react";

import { CategoryIcon, IconTile, iconTint } from "./CategoryIcon";
import styles from "./ColourPicker.module.css";

const NAMES: Readonly<Record<string, string>> = {
  amber: "Amber",
  orange: "Orange",
  rose: "Rose",
  violet: "Violet",
  blue: "Blue",
  cyan: "Cyan",
  olive: "Olive",
  slate: "Slate",
};

/** The eight colours, in the server's order (category_icons.TINTS), for a form whose view does not list them. */
export const TINTS: readonly string[] = Object.keys(NAMES);

interface ColourPickerProps {
  /** The eight colours the server offers (category_icons.TINTS), in order. */
  tints: readonly string[];
  /** The chosen colour, or null: the icon's own. */
  value: string | null;
  /** The icon chosen so far, drawn in each colour (the generic tag until one is chosen). */
  icon: string | null;
  onChange: (tint: string | null) => void;
}

export function ColourPicker({ tints, value, icon, onChange }: ColourPickerProps) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const options: (string | null)[] = [null, ...tints];
  const chosen = Math.max(
    0,
    options.findIndex((o) => o === value),
  );
  const drawn = icon ?? "tag";

  function move(event: KeyboardEvent, step: number) {
    event.preventDefault();
    const at = (chosen + step + options.length) % options.length;
    onChange(options[at] ?? null);
    buttons.current[at]?.focus();
  }

  return (
    <div className={styles.field}>
      <span className={styles.label} id="colour-label">
        Colour
      </span>
      <div role="radiogroup" aria-labelledby="colour-label" className={styles.swatches}>
        {options.map((tint, index) => {
          const name = tint === null ? `Automatic (${NAMES[iconTint(drawn)] ?? "Slate"})` : (NAMES[tint] ?? tint);
          return (
            <button
              key={tint ?? "auto"}
              ref={(element) => {
                buttons.current[index] = element;
              }}
              type="button"
              role="radio"
              aria-checked={index === chosen}
              aria-label={name}
              title={name}
              tabIndex={index === chosen ? 0 : -1}
              className={styles.swatch}
              onClick={() => {
                onChange(tint);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowRight" || event.key === "ArrowDown") move(event, 1);
                if (event.key === "ArrowLeft" || event.key === "ArrowUp") move(event, -1);
              }}
            >
              <IconTile tint={tint ?? iconTint(drawn)}>
                <CategoryIcon name={drawn} size={20} />
              </IconTile>
              {tint === null && <span className={styles.auto}>Auto</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}
