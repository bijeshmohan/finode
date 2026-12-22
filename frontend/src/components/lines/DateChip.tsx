// A day as a chip that names it ("Today, 14 Nov"), with the native date picker laid over it: the Add screen's date.
import { useToday } from "../../app/session";
import { dateChip } from "../../lib/dates";
import { Icon } from "../Icon";
import styles from "./DateChip.module.css";

interface ChipProps {
  value: string;
  onChange: (day: string) => void;
  /** What the chip is called to a screen reader. */
  label?: string;
  /** Only "Today", or the day, as the Add page's top bar has it (2026-12-13). */
  short?: boolean;
}

export function DateChip({ value, onChange, label = "Date", short = false }: ChipProps) {
  const today = useToday();
  return (
    <label className={styles.chip}>
      <Icon name="calendar" />
      <span>{short && value === today ? "Today" : dateChip(value, today)}</span>
      <input
        type="date"
        aria-label={label}
        value={value}
        required
        onChange={(event) => {
          if (event.target.value) onChange(event.target.value);
        }}
      />
    </label>
  );
}
