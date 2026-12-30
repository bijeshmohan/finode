// One row of Settings and the pages under it (.setting): a title with its value beside the chevron, opening what is
// under it; or a link to another page. Opened by the address too (/settings#currency).
import { type ReactNode, useState } from "react";
import { Link, useLocation } from "react-router";

import { Icon } from "../../components/Icon";
import { SwitchMark } from "../../components/Switch";
import styles from "./Settings.module.css";

interface RowProps {
  id: string;
  title: string;
  value?: string;
  danger?: boolean;
  children: ReactNode;
}

export function SettingRow({ id, title, value, danger = false, children }: RowProps) {
  const location = useLocation();
  // Open when the address names the row, until it is tapped (then it follows the taps).
  const [tapped, setTapped] = useState<boolean | null>(null);
  const open = tapped ?? location.hash === `#${id}`;
  return (
    <div id={id} className={styles.setting}>
      <button
        type="button"
        className={styles.head}
        aria-expanded={open}
        aria-controls={`${id}-body`}
        onClick={() => {
          setTapped(!open);
        }}
      >
        <span className={danger ? `${styles.title} ${styles.danger}` : styles.title}>{title}</span>
        {value !== undefined && <span className={styles.value}>{value}</span>}
        <Icon name="chevron-right" />
      </button>
      {open && (
        <div id={`${id}-body`} className={styles.body}>
          {children}
        </div>
      )}
    </div>
  );
}

export function SettingLink({ id, title, to, value }: { id: string; title: string; to: string; value?: string }) {
  const external = /^https?:/.test(to);
  const content = (
    <>
      <span className={styles.title}>{title}</span>
      {value !== undefined && <span className={styles.value}>{value}</span>}
    </>
  );
  return (
    <div id={id} className={styles.setting}>
      {external ? (
        <a className={styles.head} href={to}>
          {content}
        </a>
      ) : (
        <Link className={styles.head} to={to}>
          {content}
        </Link>
      )}
    </div>
  );
}

/** A setting that is on or off: the whole row turns its switch. */
export function SettingSwitch({
  id,
  title,
  line,
  on,
  onChange,
}: {
  id: string;
  title: string;
  line: string;
  on: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <div id={id} className={styles.setting}>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-labelledby={`${id}-title`}
        aria-describedby={`${id}-line`}
        className={styles.head}
        onClick={() => {
          onChange(!on);
        }}
      >
        <span>
          <span id={`${id}-title`} className={styles.title}>
            {title}
          </span>
          <span id={`${id}-line`} className={styles.tokenLine}>
            {line}
          </span>
        </span>
        <SwitchMark />
      </button>
    </div>
  );
}
