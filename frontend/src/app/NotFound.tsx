import { EmptyAction, EmptyState } from "../components/EmptyState";
import { InBar } from "../components/TopBar";

export function NotFound() {
  return (
    <>
      <InBar>
        <h1>Page not found</h1>
      </InBar>
      <EmptyState
        icon="search"
        title="Nothing at this address"
        action={
          <EmptyAction to="/envelopes" quiet>
            Go to Envelopes
          </EmptyAction>
        }
      >
        The link may be old, or mistyped.
      </EmptyState>
    </>
  );
}
