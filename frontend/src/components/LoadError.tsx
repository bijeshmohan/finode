// When a screen's data cannot be loaded: a plain heading, what went wrong in the server's words where it gave them, and
// a way to try again (never an empty screen, and never "nothing here" when there may well be something). Calm, centred
// on the page, not a red alarm: nothing was lost (2026-12-12). Two reasons are said apart, since trying again cannot
// help: no connection (the page opens by itself later), and a thing that is no longer there (`gone`).
import { ApiError } from "../api/client";
import { messageOf } from "../api/messages";
import { useOnline } from "../hooks/online";
import { EmptyAction, EmptyState } from "./EmptyState";
import { OfflineState } from "./OfflineState";

/** What a page about one thing says once that thing is gone, and the list it leads back to. */
export interface Gone {
  /** "account", "person" */
  what: string;
  /** "/accounts" */
  to: string;
  /** "Accounts" */
  list: string;
}

/** Not found, or an address that never was one (the server refuses its id). */
const isGone = (error: unknown) => error instanceof ApiError && (error.status === 404 || error.status === 422);

export function LoadError({ error, onRetry, gone }: { error: unknown; onRetry: () => void; gone?: Gone }) {
  const online = useOnline();
  if (gone && isGone(error))
    return (
      <EmptyState
        icon="search"
        title={`This ${gone.what} is gone`}
        action={
          <EmptyAction to={gone.to} quiet>
            Go to {gone.list}
          </EmptyAction>
        }
      >
        It was deleted, or the link to it is wrong.
      </EmptyState>
    );
  if (!online) return <OfflineState />;
  return (
    <EmptyState
      icon="cloud-off"
      title="Couldn’t load this"
      action={
        <EmptyAction onClick={onRetry} quiet>
          Try again
        </EmptyAction>
      }
    >
      <span role="alert">{messageOf(error)}</span>
    </EmptyState>
  );
}
