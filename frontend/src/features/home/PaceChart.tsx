// Home's pace chart: what the month has spent by the end of each day, against the month before (quiet) and the
// budget's line (dotted). The server sends every point already scaled (thousandths of the chart's height), so the
// app does no arithmetic on money: it only places the points.
import { monthName } from "../../lib/dates";
import styles from "./PaceChart.module.css";

const W = 300;
const H = 100;

function daysIn(month: string): number {
  const year = Number(month.slice(0, 4));
  const m = Number(month.slice(5, 7));
  return new Date(Date.UTC(year, m, 0)).getUTCDate();
}

interface PaceChartProps {
  month: string; // YYYY-MM
  thisMonth: number[];
  lastMonth: number[];
  budget: number | null;
  isCurrent: boolean;
  label: string;
}

export function PaceChart({ month, thisMonth, lastMonth, budget, isCurrent, label }: PaceChartProps) {
  const span = Math.max(daysIn(month), lastMonth.length, 2) - 1;
  const x = (i: number) => (i / span) * W;
  const y = (v: number) => H - (v / 1000) * H;
  const line = (points: number[]) => points.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const last = thisMonth.length - 1;
  const short = monthName(month).slice(0, 3);
  const lastDay = daysIn(month);
  return (
    <figure className={styles.chart} aria-label={label} role="img">
      <div className={styles.plot}>
        <svg viewBox={`0 0 ${String(W)} ${String(H)}`} preserveAspectRatio="none" aria-hidden="true">
          {budget !== null && (
            <line
              className={styles.budget}
              x1="0"
              x2={W}
              y1={y(budget)}
              y2={y(budget)}
              vectorEffect="non-scaling-stroke"
            />
          )}
          {lastMonth.length > 1 && (
            <polyline className={styles.last} points={line(lastMonth)} vectorEffect="non-scaling-stroke" />
          )}
          {thisMonth.length > 1 && (
            <>
              <polygon
                className={styles.area}
                points={`0,${String(H)} ${line(thisMonth)} ${x(last).toFixed(1)},${String(H)}`}
              />
              <polyline className={styles.now} points={line(thisMonth)} vectorEffect="non-scaling-stroke" />
            </>
          )}
        </svg>
        {last >= 0 && (
          <span
            className={styles.dot}
            style={{ left: `${String((x(last) / W) * 100)}%`, top: `${String((y(thisMonth[last] ?? 0) / H) * 100)}%` }}
          />
        )}
      </div>
      <figcaption className={styles.axis}>
        <span>1 {short}</span>
        {isCurrent && last > 0 && last < lastDay - 4 && (
          <span className={styles.today} style={{ left: `${String((x(last) / W) * 100)}%` }}>
            Today
          </span>
        )}
        <span>
          {lastDay} {short}
        </span>
      </figcaption>
    </figure>
  );
}
