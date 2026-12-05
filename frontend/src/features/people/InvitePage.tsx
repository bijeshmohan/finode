// Inviting a person to link with you on finode: a one-time link you send them yourself (finode sends nothing). Once
// they accept, your contact and theirs are linked; nothing in either person's books changes. The link is shown only
// once: making a new one replaces it.
import { useState } from "react";
import { Link, useParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useToday } from "../../app/session";
import { useToast } from "../../app/toast";
import form from "../../components/Forms.module.css";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { friendlyDate } from "../../lib/dates";
import styles from "./People.module.css";
import { type PersonView, useLinkAction, useMakeInvite, usePerson } from "./queries";

function share(address: string, name: string): Promise<"shared" | "copied"> {
  const text = `Link up with me on finode, ${name}:`;
  if (typeof navigator.share === "function") {
    return navigator.share({ title: "finode", text, url: address }).then(() => "shared" as const);
  }
  return navigator.clipboard.writeText(address).then(() => "copied" as const);
}

function Body({ view }: { view: PersonView }) {
  const today = useToday();
  const toast = useToast();
  const make = useMakeInvite(view.id);
  const act = useLinkAction(view.id);
  const [address, setAddress] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const name = view.name;
  const state = view.link.state;
  const until = view.link.expires_at ? friendlyDate(view.link.expires_at.slice(0, 10), today) : null;

  const intro = (
    <>
      <InBar>
        <Link className={look.back} to={`/people/${view.id}`}>
          <Icon name="back" />
          {name}
        </Link>
      </InBar>
      <h1 className={form.title}>Invite {name} to finode</h1>
    </>
  );
  if (state === "linked" || state === "blocked") {
    return (
      <>
        {intro}
        <p className={styles.lead}>
          {state === "linked" ? `${name} is linked with you already.` : `You blocked ${name}: lift it first.`}
        </p>
      </>
    );
  }

  const makeOne = () => {
    setProblem(null);
    make.mutate(undefined, {
      onSuccess: (made) => {
        setAddress(new URL(made.path, window.location.origin).toString());
      },
      onError: (e) => {
        setProblem(messageOf(e));
      },
    });
  };

  return (
    <>
      {intro}
      <p className={styles.lead}>
        If {name} uses finode, link your contact with them: later you can send them a shared bill to accept. Their books
        stay theirs and yours stay yours. You send the link yourself; it works once and only for a week.
      </p>
      {address ? (
        <div className={form.form}>
          <label>
            The link for {name}
            <input
              type="text"
              readOnly
              value={address}
              onFocus={(event) => {
                event.target.select();
              }}
            />
          </label>
          {problem && (
            <p className={form.error} role="alert">
              {problem}
            </p>
          )}
          <div>
            <button
              type="button"
              className={form.primary}
              onClick={() => {
                share(address, name).then(
                  (how) => {
                    if (how === "copied") toast("Link copied");
                  },
                  () => {
                    setProblem("could not share it: copy the link above instead!");
                  },
                );
              }}
            >
              Send the link
            </button>
          </div>
        </div>
      ) : (
        <div className={form.form}>
          {state === "invited" && (
            <p className={styles.hint}>
              You invited {name} already{until ? `; it holds until ${until}` : ""}. A new link replaces that one.
            </p>
          )}
          {problem && (
            <p className={form.error} role="alert">
              {problem}
            </p>
          )}
          <div>
            <button
              type="button"
              className={form.primary}
              disabled={make.isPending}
              aria-busy={make.isPending}
              onClick={makeOne}
            >
              Make a link
            </button>
          </div>
          {state === "invited" && (
            <p className={look.toggle}>
              <button
                type="button"
                className={look.linkButton}
                onClick={() => {
                  act.mutate("cancel", {
                    onSuccess: () => {
                      toast("Invite stopped");
                    },
                    onError: (e) => {
                      setProblem(messageOf(e));
                    },
                  });
                }}
              >
                Stop the invite
              </button>
            </p>
          )}
        </div>
      )}
    </>
  );
}

/** /people/:contactId/invite. */
export function InvitePage() {
  const { contactId = "" } = useParams();
  const query = usePerson(contactId);
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return <h1 className="sr-only">Invite</h1>;
  return <Body view={query.data} />;
}
