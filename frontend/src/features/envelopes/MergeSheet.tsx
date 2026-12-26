// Merging an envelope into another: pick the one that stays, see what it will hold (the server's figures, from a dry
// run), then merge. The envelope being looked at is deleted, so the page moves on to the one that stays.
import { useState } from "react";
import { useNavigate } from "react-router";

import { messageOf } from "../../api/messages";
import { useToast } from "../../hooks/toast";
import form from "../../components/Forms.module.css";
import { Picker } from "../../components/lines/Picker";
import look from "../../components/Page.module.css";
import { Sheet } from "../../components/Sheet";
import styles from "./Envelopes.module.css";
import { Money } from "./EnvelopesPage";
import { type EnvelopeRow, useMergeEnvelope, useMergePreview } from "./queries";

interface MergeSheetProps {
  open: boolean;
  onClose: () => void;
  /** The envelope that goes. */
  envelope: EnvelopeRow;
  /** The open envelopes it can become part of. */
  others: EnvelopeRow[];
}

export function MergeSheet({ open, onClose, ...rest }: MergeSheetProps) {
  return (
    <Sheet open={open} onClose={onClose} title={`Merge ${rest.envelope.name}`}>
      {open && <Body {...rest} />}
    </Sheet>
  );
}

const counted = (n: number, one: string, many: string) => `${String(n)} ${n === 1 ? one : many}`;

function Body({ envelope, others }: Omit<MergeSheetProps, "open" | "onClose">) {
  const toast = useToast();
  const navigate = useNavigate();
  const [into, setInto] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const preview = useMergePreview(envelope.envelope_id, into);
  const merge = useMergeEnvelope();
  const target = others.find((o) => o.envelope_id === into);
  const problem = merge.error ?? preview.error;
  const groups = [
    {
      title: "Envelopes",
      options: others.map((o) => ({ id: o.envelope_id, label: o.name, budget: false, balance: o.balance })),
    },
  ];
  const line = (name: string, value: string) => (
    <div className={styles.row}>
      <span className={styles.main}>
        <span className={styles.name}>{name}</span>
      </span>
      <Money value={value} />
    </div>
  );
  return (
    <form
      className={form.form}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!into || !preview.data) return;
        merge.mutate(
          { id: envelope.envelope_id, into },
          {
            onSuccess: (done) => {
              toast(`${done.source} merged into ${done.into}`);
              void navigate(`/envelopes/${into}`, { replace: true });
            },
          },
        );
      }}
    >
      <div className={form.field}>
        <span aria-hidden="true">Into</span>
        <button
          type="button"
          className={form.pick}
          aria-haspopup="dialog"
          aria-label={`Into: ${target?.name ?? "Choose an envelope"}`}
          onClick={() => {
            setPicking(true);
          }}
        >
          <span>{target?.name ?? "Choose an envelope"}</span>
        </button>
      </div>
      {preview.data && (
        <>
          <div className={styles.list}>
            {line(preview.data.source, preview.data.balance_moved)}
            {line(preview.data.into, preview.data.into_balance)}
            {line(`${preview.data.into} after merging`, preview.data.balance_after)}
          </div>
          <p className={look.muted}>
            {preview.data.into} takes over {counted(preview.data.entries_moved, "entry", "entries")} and{" "}
            {counted(preview.data.fills_moved, "fill or move", "fills and moves")} from {preview.data.source}, and{" "}
            {preview.data.source} is deleted. Unallocated and your accounts stay as they are. This can’t be undone.
          </p>
        </>
      )}
      {problem && (
        <p className={form.error} role="alert">
          {messageOf(problem)}
        </p>
      )}
      <button
        type="submit"
        className={form.primary}
        disabled={!preview.data || merge.isPending}
        aria-busy={merge.isPending}
      >
        {target ? `Merge into ${target.name}` : "Merge"}
      </button>
      <Picker
        open={picking}
        title="Merge into"
        groups={groups}
        value={into ?? ""}
        onChange={(id) => {
          merge.reset();
          setInto(id);
          setPicking(false);
        }}
        onClose={() => {
          setPicking(false);
        }}
      />
    </form>
  );
}
