// The "…" beside Save: everything an entry may also say (the owner's choice, 2026-12-24, the quiet page), a line each, so
// that the page itself shows only what every entry needs. It opens over the page, above its button, in the usual look.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Icon, type IconName } from "../../components/Icon";
import styles from "./EntryMenu.module.css";

export interface MenuItem {
  icon: IconName;
  label: string;
  onPick: () => void;
}

export function EntryMenu({ items }: { items: MenuItem[] }) {
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ left: number; bottom: number } | null>(null);
  const open = at !== null;

  useEffect(() => {
    if (!open) return;
    panel.current?.querySelector("button")?.focus();
    const close = () => {
      setAt(null);
    };
    window.addEventListener("resize", close);
    return () => {
      window.removeEventListener("resize", close);
    };
  }, [open]);

  const leave = () => {
    setAt(null);
    button.current?.focus();
  };

  return (
    <>
      <button
        ref={button}
        type="button"
        className={styles.button}
        aria-label="More"
        aria-expanded={open}
        onClick={() => {
          const box = button.current?.getBoundingClientRect();
          if (box) setAt({ left: box.left, bottom: window.innerHeight - box.top + 8 });
        }}
      >
        <Icon name="more" />
      </button>
      {at &&
        createPortal(
          <div
            role="presentation"
            className={styles.behind}
            onClick={leave}
            onKeyDown={(event) => {
              if (event.key === "Escape") leave();
            }}
          >
            <div ref={panel} role="group" aria-label="Add to this entry" className={styles.panel} style={at}>
              {items.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  onClick={(event) => {
                    event.stopPropagation();
                    setAt(null);
                    item.onPick();
                  }}
                >
                  <Icon name={item.icon} />
                  {item.label}
                </button>
              ))}
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
