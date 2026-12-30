// The mark of something that is on or off, in a button with role="switch": the knob slides, the track fills when the
// button is checked. The whole row is what one taps.
import styles from "./Switch.module.css";

export function SwitchMark() {
  return <span className={styles.switch} aria-hidden="true" />;
}
