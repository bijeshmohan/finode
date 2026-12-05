// Opening an invite someone sent you: link them with one of your people, or add them as a new person, or say no
// (quietly: they only see their invite run out). Nothing in either person's books changes.
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useToday } from "../../app/session";
import { useToast } from "../../app/toast";
import form from "../../components/Forms.module.css";
import { Picker } from "../../components/lines/Picker";
import look from "../../components/Page.module.css";
import { friendlyDate } from "../../lib/dates";
import styles from "./People.module.css";
import { type InviteView, useAnswerInvite, useOpenInvite } from "./queries";

function Body({ token, view }: { token: string; view: InviteView }) {
  const today = useToday();
  const toast = useToast();
  const navigate = useNavigate();
  const answer = useAnswerInvite(token);
  const who = view.inviter_name;
  const [existing, setExisting] = useState(view.people.length > 0);
  const [contactId, setContactId] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const [name, setName] = useState(who.slice(0, 30));
  const [problem, setProblem] = useState<string | null>(null);
  const chosen = view.people.find((p) => p.id === contactId)?.name ?? "Choose…";
  const groups = [
    { title: "People", options: view.people.map((p) => ({ id: p.id, label: p.name, balance: null, budget: true })) },
  ];

  const done = (said: string) => {
    toast(said);
    void navigate("/people", { replace: true });
  };
  const fail = (e: unknown) => {
    setProblem(messageOf(e));
  };
  const accept = () => {
    setProblem(null);
    if (existing && !contactId) {
      setProblem(`choose who ${who} is in your people!`);
      return;
    }
    if (!existing && !name.trim()) {
      setProblem("enter a name!");
      return;
    }
    const body = existing && contactId ? { contact_id: contactId } : { name: name.trim() };
    answer.mutate(
      { accept: true, ...body },
      {
        onSuccess: () => {
          done(`Linked with ${who}`);
        },
        onError: fail,
      },
    );
  };

  return (
    <>
      <h1 className={form.title}>{who} invited you</h1>
      <p className={styles.lead}>
        Link {who} with one of your people on finode, so the two of you can send each other shared bills to accept. Your
        books stay yours: {who} sees nothing in them. The invite holds until{" "}
        {friendlyDate(view.expires_at.slice(0, 10), today)}.
      </p>
      <form
        className={form.form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          accept();
        }}
      >
        {view.people.length > 0 && (
          <div className={form.chips} role="group" aria-label={`Who ${who} is`}>
            <button
              type="button"
              className={form.chip}
              aria-pressed={existing}
              onClick={() => {
                setExisting(true);
              }}
            >
              In your people
            </button>
            <button
              type="button"
              className={form.chip}
              aria-pressed={!existing}
              onClick={() => {
                setExisting(false);
              }}
            >
              A new person
            </button>
          </div>
        )}
        {existing ? (
          <div className={form.field}>
            <span aria-hidden="true">Person</span>
            <button
              type="button"
              className={form.pick}
              aria-haspopup="dialog"
              aria-label={`Person: ${chosen}`}
              onClick={() => {
                setPicking(true);
              }}
            >
              <span>{chosen}</span>
            </button>
          </div>
        ) : (
          <label>
            Name in your people
            <input
              type="text"
              maxLength={30}
              value={name}
              onChange={(event) => {
                setName(event.target.value);
              }}
            />
          </label>
        )}
        {problem && (
          <p className={form.error} role="alert">
            {problem}
          </p>
        )}
        <div>
          <button type="submit" className={form.primary} disabled={answer.isPending} aria-busy={answer.isPending}>
            Link
          </button>
        </div>
      </form>
      <p className={look.toggle}>
        <button
          type="button"
          className={look.linkButton}
          disabled={answer.isPending}
          onClick={() => {
            setProblem(null);
            answer.mutate(
              { accept: false },
              {
                onSuccess: () => {
                  done("Invite declined");
                },
                onError: fail,
              },
            );
          }}
        >
          No, thanks
        </button>
      </p>
      {picking && (
        <Picker
          open
          title="Person"
          groups={groups}
          value={contactId}
          onChange={setContactId}
          onClose={() => {
            setPicking(false);
          }}
        />
      )}
    </>
  );
}

/** /invite/:token. */
export function AcceptInvitePage() {
  const { token = "" } = useParams();
  const query = useOpenInvite(token);
  if (query.isError) {
    return (
      <>
        <h1 className={form.title}>Invite</h1>
        <p className={styles.lead} role="alert">
          {messageOf(query.error)}
        </p>
        <p>
          <Link to="/people">Go to People</Link>
        </p>
      </>
    );
  }
  if (!query.data) return <h1 className="sr-only">Invite</h1>;
  return <Body token={token} view={query.data} />;
}
