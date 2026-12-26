// The To sort list: entries that still need a category or an envelope (docs/developer/categories-and-envelopes.md).
import { useQuery } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { VIEWS } from "../../api/views";

/** The entries that still need an envelope or a category, newest first. */
export function useToSort() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "to-sort"],
    queryFn: () => data(api.GET("/api/views/to-sort")),
  });
}
