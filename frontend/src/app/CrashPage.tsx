// What stands in for a page that stopped working. The first time it asks whether to send a report, and the answer sets
// the switch in Settings; after that it only offers to reload. The bars stay around it, so another page is a tap away.
import { useEffect, useState } from "react";
import { useRouteError } from "react-router";

import { EmptyAction, EmptyState } from "../components/EmptyState";
import { useSendCrash } from "../hooks/crashes";
import { reload } from "../hooks/leave";
import { chooseCrashReports, describeCrash, readCrashChoice } from "../lib/crashes";

export function CrashPage() {
  const error = useRouteError();
  const send = useSendCrash();
  // As it was when the page stopped: answering must not change what is on screen before it reloads.
  const [asks] = useState(() => readCrashChoice() === null && describeCrash(error) !== null);
  useEffect(() => {
    void send(error);
  }, [send, error]);
  if (!asks) {
    return (
      <EmptyState
        icon="info"
        title="This page stopped working"
        action={<EmptyAction onClick={reload}>Reload</EmptyAction>}
      >
        Your books are safe.
      </EmptyState>
    );
  }
  return (
    <EmptyState
      icon="info"
      title="This page stopped working"
      action={
        <>
          <EmptyAction
            onClick={() => {
              chooseCrashReports(true);
              void send(error).finally(reload);
            }}
          >
            Send and reload
          </EmptyAction>
          <EmptyAction
            quiet
            onClick={() => {
              chooseCrashReports(false);
              reload();
            }}
          >
            Reload
          </EmptyAction>
        </>
      }
    >
      Your books are safe. Send a report when this happens? It says which part of the code failed, never what you
      entered, or who you are.
    </EmptyState>
  );
}

/** Outside a session (signing in, the public pages) there is nobody to ask and nowhere to send it. */
export function PlainCrashPage() {
  return (
    <EmptyState
      icon="info"
      title="This page stopped working"
      action={<EmptyAction onClick={reload}>Reload</EmptyAction>}
    >
      Your books are safe.
    </EmptyState>
  );
}
