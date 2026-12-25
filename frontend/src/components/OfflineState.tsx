// A page that cannot load because the device has no connection: it says so instead of staying grey, and opens by itself
// once the connection is back (TanStack Query carries on with the requests it held).
import { EmptyState } from "./EmptyState";

export function OfflineState() {
  return (
    <div data-offline="">
      <EmptyState icon="cloud-off" title="You’re offline">
        finode on the web needs a connection. This page opens by itself when you’re back.
      </EmptyState>
    </div>
  );
}
