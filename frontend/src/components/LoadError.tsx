// When a screen's data cannot be loaded: a plain heading, what went wrong in the server's words where it gave them, and
// a way to try again (never an empty screen, and never "nothing here" when there may well be something). Calm, centred
// on the page, not a red alarm: nothing was lost (2026-12-12).
import { messageOf } from "../api/messages";
import { Icon } from "./Icon";
import styles from "./LoadError.module.css";

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className={styles.box}>
      <span className={styles.mark} aria-hidden="true">
        <Icon name="cloud-off" />
      </span>
      <p className={styles.title}>Couldn’t load this</p>
      <p className={styles.error} role="alert">
        {messageOf(error)}
      </p>
      <button type="button" className={styles.retry} onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
