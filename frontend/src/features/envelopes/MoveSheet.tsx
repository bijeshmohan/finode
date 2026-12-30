// Moving money between envelopes, like a transfer: from Unallocated or an envelope, to an envelope or back to
// Unallocated. Cover opens it from Unallocated with the shortfall typed in. Taking more than an envelope holds asks
// first ("it will be short"), then sends allow_short.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useGrouping, usePlaces } from "../../hooks/currency";
import { useToast } from "../../hooks/toast";
import { AmountField } from "../../components/AmountField";
import form from "../../components/Forms.module.css";
import { Picker } from "../../components/lines/Picker";
import { Sheet } from "../../components/Sheet";
import { tidyAmount } from "../../lib/amount";
import { useMoveEnvelope } from "./queries";

export interface Pot {
  /** An envelope's id; null is Unallocated. */
  id: string | null;
  name: string;
  balance: string;
}

interface MoveSheetProps {
  open: boolean;
  onClose: () => void;
  title: string;
  /** Unallocated and the envelopes money can move between. */
  pots: Pot[];
  from: string | null;
  to: string | null;
  amount?: string;
}

const UNALLOCATED = "unallocated";

export function MoveSheet({ open, onClose, title, pots, from, to, amount = "" }: MoveSheetProps) {
  return (
    <Sheet open={open} onClose={onClose} title={title}>
      {open && <Body onClose={onClose} pots={pots} from={from} to={to} amount={amount} />}
    </Sheet>
  );
}

function Body({ onClose, pots, ...start }: Omit<MoveSheetProps, "open" | "title"> & { amount: string }) {
  const grouping = useGrouping();
  const places = usePlaces();
  const toast = useToast();
  const move = useMoveEnvelope();
  const [from, setFrom] = useState<string | null>(start.from);
  const [to, setTo] = useState<string | null>(start.to);
  const [amount, setAmount] = useState(start.amount);
  const [picking, setPicking] = useState<"From" | "To" | null>(null);
  const [short, setShort] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const nameOf = (id: string | null) => {
    /* v8 ignore next -- @preserve: every envelope that can be chosen is one of the pots */
    return pots.find((p) => p.id === id)?.name ?? "Unallocated";
  };
  const groups = [
    {
      title: "Envelopes",
      options: pots.map((p) => ({ id: p.id ?? UNALLOCATED, label: p.name, budget: false, balance: p.balance })),
    },
  ];
  const field = (label: "From" | "To", value: string | null) => (
    <div className={form.field}>
      <span aria-hidden="true">{label}</span>
      <button
        type="button"
        className={form.pick}
        aria-haspopup="dialog"
        aria-label={`${label}: ${nameOf(value)}`}
        onClick={() => {
          setPicking(label);
        }}
      >
        <span>{nameOf(value)}</span>
      </button>
    </div>
  );
  const send = (allowShort: boolean) => {
    setProblem(null);
    if (from === to) {
      setProblem("Choose two different envelopes.");
      return;
    }
    move.mutate(
      {
        from_envelope_id: from,
        to_envelope_id: to,
        amount: tidyAmount(amount, places).replace(/,/g, "") || "0",
        allow_short: allowShort,
      },
      {
        onSuccess: () => {
          toast("Money moved");
          onClose();
        },
        onError: (e) => {
          const text = messageOf(e);
          if (text.includes("would leave it short")) setShort(true);
          else setProblem(text);
        },
      },
    );
  };
  return (
    <form
      className={form.form}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        send(short);
      }}
    >
      {field("From", from)}
      {field("To", to)}
      <AmountField
        id="move-amount"
        label="Amount"
        value={amount}
        onChange={setAmount}
        places={places}
        grouping={grouping}
        big
      />
      {short && (
        <p className={form.error} role="alert">
          That is more than {nameOf(from)} holds: it will be short. Move it anyway?
        </p>
      )}
      {problem && (
        <p className={form.error} role="alert">
          {problem}
        </p>
      )}
      <button type="submit" className={form.primary} disabled={move.isPending} aria-busy={move.isPending}>
        {short ? "Move anyway" : "Move money"}
      </button>
      <Picker
        open={picking !== null}
        title={picking ?? ""}
        groups={groups}
        value={(picking === "From" ? from : to) ?? UNALLOCATED}
        onChange={(id) => {
          const chosen = id === UNALLOCATED ? null : id;
          if (picking === "From") setFrom(chosen);
          else setTo(chosen);
          setShort(false);
          setPicking(null);
        }}
        onClose={() => {
          setPicking(null);
        }}
      />
    </form>
  );
}
