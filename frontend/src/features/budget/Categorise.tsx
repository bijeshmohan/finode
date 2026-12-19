// Entries saved without a category (2026-12-13, the owner's choice: recording and saying what it was for are two
// steps). Budgets shows one card while any wait; it opens a sheet that goes through them one at a time, newest first:
// the entry, the categories its payee went to before (outlined), then every category of its kind. One tap files it and
// shows the next; Skip leaves it for later.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useGrouping } from "../../app/currency";
import { useToast } from "../../app/toast";
import { CategoryIcon, CategoryIconTile, iconTint } from "../../components/CategoryIcon";
import { Icon } from "../../components/Icon";
import { KindDot } from "../../components/KindSheet";
import { RowLine } from "../../components/RowLine";
import { Sheet } from "../../components/Sheet";
import { SignedAmount } from "../../components/SignedAmount";
import { formatMoney } from "../../lib/money";
import { positive } from "../../lib/split";
import styles from "./Categorise.module.css";
import { type ToCategoriseView, type WaitingSummary, useFileEntry, useRefreshViews, useToCategorise } from "./queries";

type Waiting = ToCategoriseView["entries"][number];
type Chip = ToCategoriseView["categories"][number];

export function CategoriseCard({ waiting }: { waiting: WaitingSummary }) {
  const grouping = useGrouping();
  const [open, setOpen] = useState(false);
  if (waiting.count === 0 && !open) return null;
  const money = positive(waiting.spent) ? waiting.spent : waiting.earned;
  return (
    <>
      {waiting.count > 0 && (
        <button
          type="button"
          className={styles.card}
          onClick={() => {
            setOpen(true);
          }}
        >
          <CategoryIconTile name="circle-dashed" tint="amber" />
          <span className={styles.cardText}>
            <b>
              {waiting.count} {waiting.count === 1 ? "entry" : "entries"} to categorise
            </b>
            <span>{formatMoney(money, grouping)} · not filed yet</span>
          </span>
          <Icon name="chevron-right" />
        </button>
      )}
      {open && (
        <CategoriseSheet
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </>
  );
}

function CategoriseSheet({ onClose }: { onClose: () => void }) {
  const query = useToCategorise(true);
  const file = useFileEntry();
  const refresh = useRefreshViews();
  const toast = useToast();
  const [done, setDone] = useState<string[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const entries = (query.data?.entries ?? []).filter((e) => !done.includes(e.row.id));
  const left = entries.filter((e) => !skipped.includes(e.row.id));
  const entry = left[0];
  const close = () => {
    void refresh();
    onClose();
  };
  const choose = (current: Waiting, chip: Chip) => {
    file.mutate(
      { transactionId: current.row.id, categoryId: chip.id },
      {
        onSuccess: (after) => {
          setDone((now) => [...now, current.row.id]);
          if (after.count === 0) {
            toast("Everything is filed");
            close();
          }
        },
      },
    );
  };
  const total = entries.length + done.length;
  return (
    <Sheet open onClose={close} title="Categorise">
      {query.isError && <p className={styles.error}>{messageOf(query.error)}</p>}
      {entry ? (
        <Entry
          key={entry.row.id}
          entry={entry}
          chips={query.data?.categories ?? []}
          busy={file.isPending}
          onChoose={(chip) => {
            choose(entry, chip);
          }}
        />
      ) : (
        query.data && <p className={styles.empty}>Nothing else waits for now.</p>
      )}
      {file.isError && (
        <p className={styles.error} role="alert">
          {messageOf(file.error)}
        </p>
      )}
      <div className={styles.foot}>
        {entry ? (
          <button
            type="button"
            className={styles.skip}
            onClick={() => {
              setSkipped((now) => [...now, entry.row.id]);
            }}
          >
            Skip for now
          </button>
        ) : (
          <button type="button" className={styles.skip} onClick={close}>
            Done
          </button>
        )}
        {total > 0 && (
          <span className={styles.count}>
            {Math.min(done.length + skipped.length + 1, total)} of {total}
          </span>
        )}
      </div>
    </Sheet>
  );
}

function Entry({
  entry,
  chips,
  busy,
  onChoose,
}: {
  entry: Waiting;
  chips: Chip[];
  busy: boolean;
  onChoose: (chip: Chip) => void;
}) {
  const kind = entry.kind === "earning" ? "income" : "expense";
  const fitting = chips.filter((c) => c.kind === entry.kind);
  const suggested = entry.suggested.flatMap((id) => fitting.filter((c) => c.id === id));
  const rest = fitting.filter((c) => !entry.suggested.includes(c.id));
  const chip = (c: Chip, outlined: boolean) => (
    <button
      key={c.id}
      type="button"
      className={outlined ? `${styles.chip} ${styles.suggested}` : styles.chip}
      disabled={busy}
      data-tint={c.tint ?? iconTint(c.icon)}
      onClick={() => {
        onChoose(c);
      }}
    >
      <span className={styles.chipIcon} data-tint={c.tint ?? iconTint(c.icon)}>
        <CategoryIcon name={c.icon} size={16} />
      </span>
      {c.name}
    </button>
  );
  return (
    <>
      <div className={styles.entry}>
        <KindDot kind={kind} />
        <span className={styles.entryText}>
          <b>{entry.row.title}</b>
          <span>
            <RowLine line={entry.row.line} />
          </span>
        </span>
        <span className={styles.amount}>
          <SignedAmount value={entry.amount} sign={kind === "income" ? "+" : "−"} />
        </span>
      </div>
      {suggested.length > 0 && (
        <>
          <p className={styles.hint}>
            {entry.row.title} usually goes to {suggested[0]?.name}
          </p>
          <div className={styles.chips}>{suggested.map((c) => chip(c, true))}</div>
        </>
      )}
      <div className={styles.chips} role="group" aria-label={entry.kind === "spending" ? "Envelopes" : "Categories"}>
        {rest.map((c) => chip(c, false))}
      </div>
    </>
  );
}
