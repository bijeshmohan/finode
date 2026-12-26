// The envelopes as they are now, which the Envelopes page shows and an entry's split chooses from.
import { useQuery } from "@tanstack/react-query";

import { data } from "./client";
import { useApi } from "./context";
import type { components } from "./schema";
import { VIEWS } from "./views";

export type EnvelopesView = components["schemas"]["EnvelopesView"];

export function useEnvelopes() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelopes"],
    queryFn: () => data(api.GET("/api/views/envelopes")),
  });
}
