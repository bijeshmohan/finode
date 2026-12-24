// A new account, category or envelope made from the Add screen's picker: an account is one of the types (the one the side
// the picker was opened for comes first), a category names its icon, an envelope only its name (it starts empty). The server checks the name; once made,
// it is chosen on the row the picker was opened from.
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { usePlaces } from "../../app/currency";
import { Chips } from "../../components/Chips";
import { Icon } from "../../components/Icon";
import { IconPicker } from "../../components/IconPicker";
import { Sheet } from "../../components/Sheet";
import { tidyAmount } from "../../lib/amount";
import styles from "./QuickAdd.module.css";
import { type AccountTypeOption, useAddAccount, useAddCategory, useAddEnvelope } from "./queries";

export type QuickKind =
  { what: "account"; root: string } | { what: "category"; kind: "expense" | "income" } | { what: "envelope" };

interface QuickAddProps {
  making: QuickKind;
  /** The name typed in the picker's search, to start with. */
  startName?: string;
  accountTypes: AccountTypeOption[];
  onMade: (id: string) => void;
  onClose: () => void;
}

export function QuickAdd({ making, startName = "", accountTypes, onMade, onClose }: QuickAddProps) {
  const places = usePlaces();
  const addAccount = useAddAccount();
  const addCategory = useAddCategory();
  const addEnvelope = useAddEnvelope();
  const account = making.what === "account";
  const category = making.what === "category";
  const noun = making.what;
  const title = `New ${noun}`;
  const [name, setName] = useState(startName);
  // Every type, starting on the one the side was opened for (its first heading: "Cash" for Paid from).
  const offered = accountTypes;
  const [type, setType] = useState<AccountTypeOption["key"] | "">(
    account ? (offered.find((t) => t.name === making.root)?.key ?? offered[0]?.key ?? "") : "",
  );
  const [balance, setBalance] = useState("");
  const [icon, setIcon] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const pending = addAccount.isPending || addCategory.isPending || addEnvelope.isPending;
  const error = addAccount.error ?? addCategory.error ?? addEnvelope.error;
  const made = (created: { id: string }) => {
    onMade(created.id);
    onClose();
  };

  const submit = () => {
    if (making.what === "account") {
      if (!type) return;
      const opening = balance.trim() ? tidyAmount(balance, places).replace(/,/g, "") : "0";
      addAccount.mutate({ name: name.trim(), type, balance: opening, bill_rounding: "none" }, { onSuccess: made });
    } else if (making.what === "envelope") {
      addEnvelope.mutate({ name: name.trim() }, { onSuccess: made });
    } else {
      if (!icon) {
        setProblem("Choose an icon");
        return;
      }
      setProblem(null);
      addCategory.mutate({ name: name.trim(), kind: making.kind, icon }, { onSuccess: made });
    }
  };

  return (
    <Sheet open onClose={onClose} title={title} showTitle={false}>
      <div className={styles.head}>
        <h2>{title}</h2>
        <button type="button" className={styles.close} aria-label="Close" onClick={onClose}>
          <Icon name="close" />
        </button>
      </div>
      <form
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <label>
          Name
          <input
            type="text"
            maxLength={40}
            required
            // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the sheet is opened to type this name
            autoFocus
            autoComplete="off"
            placeholder={category && making.kind === "income" ? "e.g. Freelance" : "e.g. Pharmacy"}
            value={name}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </label>
        {account && (
          <div className={styles.field}>
            <span>Kind</span>
            <Chips
              label="Kind of account"
              options={offered.map((t) => ({ value: t.key, label: t.name, icon: t.icon }))}
              value={type}
              onChange={setType}
            />
          </div>
        )}
        {account && (
          <label>
            Current balance
            <input
              type="text"
              inputMode="decimal"
              placeholder="0.00"
              autoComplete="off"
              value={balance}
              onChange={(event) => {
                setBalance(event.target.value);
              }}
            />
            <span className={styles.hint}>Optional. Recorded as an opening balance dated today.</span>
          </label>
        )}
        {category && (
          <IconPicker
            value={icon}
            onChange={(chosen) => {
              setIcon(chosen);
              setProblem(null);
            }}
          />
        )}
        {(problem ?? error) && (
          <p className={styles.error} role="alert">
            {problem ?? messageOf(error)}
          </p>
        )}
        <div className={styles.actions}>
          <button type="submit" className={styles.primary} disabled={pending} aria-busy={pending}>
            {`Add ${noun}`}
          </button>
          <button type="button" className={styles.secondary} onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Sheet>
  );
}
