// Adding or editing an envelope: its name and a note (no icon and no colour: those are a
// category's, the owner's rule, 2026-12-23). An edit sends only what changed. Since
// 2026-12-19 an envelope is its own record, apart from categories (docs/developer/categories-and-envelopes.md).
// Opened with `back` (Envelopes, an envelope's page) it goes back there; otherwise to Envelopes.
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useTabTitle } from "../../hooks/title";
import { useToast } from "../../hooks/toast";
import { useGoBack } from "../../hooks/trail";
import form from "../../components/Forms.module.css";
import { BackLink } from "../../components/BackLink";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { InBar } from "../../components/TopBar";
import { safeNext } from "../../lib/safeNext";
import { type EnvelopeInfo, type EnvelopeUpdate, useEnvelopeChange, useEnvelopeInfo } from "./queries";

function FormBody({
  envelope,
  from,
  idea = "",
}: {
  envelope: EnvelopeInfo | null;
  from: string | null;
  idea?: string;
}) {
  const toast = useToast();
  const goBack = useGoBack();
  const change = useEnvelopeChange();
  const remove = useEnvelopeChange();
  const [name, setName] = useState(envelope?.name ?? idea);
  const [note, setNote] = useState(envelope?.details ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const back = from ? safeNext(from) : "/envelopes";
  const title = envelope ? "Edit envelope" : "Add envelope";
  useTabTitle(title);

  const submit = () => {
    setProblem(null);
    const details = note.trim() || null;
    const done = (said: string, to: string) => () => {
      toast(said);
      goBack(to);
    };
    const failed = (e: unknown) => {
      setProblem(messageOf(e));
    };
    if (!envelope) {
      change.mutate(
        { action: "add", body: { name: name.trim(), details } },
        { onSuccess: done("Envelope added", back), onError: failed },
      );
      return;
    }
    const changes: EnvelopeUpdate = {};
    if (name.trim() !== envelope.name) changes.name = name.trim();
    if (details !== (envelope.details ?? null)) changes.details = details;
    if (Object.keys(changes).length === 0) {
      goBack(back);
      return;
    }
    change.mutate(
      { action: "update", id: envelope.id, body: changes },
      { onSuccess: done("Envelope updated", back), onError: failed },
    );
  };

  return (
    <>
      <InBar>
        <BackLink className={look.back} to={back}>
          <Icon name="back" />
          {back === "/envelopes" ? "Envelopes" : (envelope?.name ?? "Back")}
        </BackLink>
      </InBar>
      <h1 className={form.title}>{title}</h1>
      <form
        className={form.form}
        noValidate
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
            placeholder="e.g. Groceries"
            value={name}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </label>
        <details className={form.note} open={envelope?.details ? true : undefined}>
          <summary>{envelope?.details ? "Note" : "+ Add a note"}</summary>
          <label>
            <input
              type="text"
              maxLength={200}
              aria-label="Notes"
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </label>
        </details>
        {problem && (
          <p className={form.error} role="alert">
            {problem}
          </p>
        )}
        <div>
          <button type="submit" className={form.primary} disabled={change.isPending} aria-busy={change.isPending}>
            {envelope ? "Save changes" : "Add envelope"}
          </button>
        </div>
      </form>
      {envelope && (
        <section className={form.danger}>
          {remove.isError && (
            <p className={form.error} role="alert">
              {messageOf(remove.error)}
            </p>
          )}
          <button
            type="button"
            className={form.dangerButton}
            disabled={remove.isPending}
            onClick={() => {
              if (!window.confirm(`Delete envelope '${envelope.name}'?`)) return;
              remove.mutate(
                { action: "delete", id: envelope.id },
                {
                  onSuccess: () => {
                    toast("Envelope deleted");
                    goBack("/envelopes");
                  },
                },
              );
            }}
          >
            <Icon name="trash" />
            Delete envelope
          </button>
          <p className={form.dangerHint}>
            An envelope that was never used is removed for good. One with history is closed: what it holds goes back to
            Unallocated, and it leaves your lists.
          </p>
        </section>
      )}
    </>
  );
}

/** /envelopes/new (?back=, ?name= to start from an idea) and /envelopes/:envelopeId/edit (?back=). */
export function EnvelopeForm() {
  const { envelopeId } = useParams();
  const [params] = useSearchParams();
  const info = useEnvelopeInfo(envelopeId);
  if (!envelopeId) return <FormBody envelope={null} from={params.get("back")} idea={params.get("name") ?? ""} />;
  if (info.isError)
    return (
      <LoadError
        error={info.error}
        onRetry={() => void info.refetch()}
        gone={{ what: "envelope", to: "/envelopes", list: "Envelopes" }}
      />
    );
  if (!info.data) return <h1 className="sr-only">Edit</h1>;
  return <FormBody key={info.data.id} envelope={info.data} from={params.get("back")} />;
}
