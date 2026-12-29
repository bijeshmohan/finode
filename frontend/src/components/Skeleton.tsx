// While a screen's data is on its way: grey shapes where its hero and rows will be (2026-12-12), instead of a blank
// page. They appear only after a moment, so a quick load never flashes them, and shimmer gently (still with reduced
// motion). Without a connection the data is not on its way: it says that instead.
// Screen readers read "Loading" (not as a status: the toast region is the page's one live status).
import { useOnline } from "../hooks/online";
import { OfflineState } from "./OfflineState";
import look from "./Page.module.css";
import styles from "./Skeleton.module.css";

export function Skeleton({
  hero = true,
  card = true,
  rows = 6,
}: {
  hero?: boolean;
  /** Whether the page's figure comes on a card, or straight on the page (an account's, an envelope's). */
  card?: boolean;
  rows?: number;
}) {
  const online = useOnline();
  if (!online) return <OfflineState />;
  return (
    <div className={styles.skeleton} aria-busy="true" data-testid="skeleton">
      <span className="sr-only">Loading</span>
      {hero && (
        <div className={card ? `${look.hero} ${styles.hero}` : styles.plain} aria-hidden="true">
          <i className={styles.label} />
          <i className={styles.figure} />
          <i className={styles.line} />
        </div>
      )}
      <div aria-hidden="true">
        {Array.from({ length: rows }, (_, row) => (
          <div key={row} className={styles.row}>
            <i className={styles.tile} />
            <span className={styles.text}>
              <i className={styles.title} style={{ width: `${String(40 + ((row * 23) % 35))}%` }} />
              <i className={styles.sub} />
            </span>
            <i className={styles.amount} />
          </div>
        ))}
      </div>
    </div>
  );
}
