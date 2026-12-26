// A line at the top of a page already loaded, while the device has no connection (finode on the web works online only:
// nothing is saved for later). A page with nothing to show says so itself (components/OfflineState), without this line.
import { useOnline } from "../hooks/online";
import styles from "./Layout.module.css";

export function Offline() {
  if (useOnline()) return null;
  return (
    <div className={styles.netBanner} role="status">
      You’re offline. finode needs a connection to show and save your books.
    </div>
  );
}
