// What is coming up (the monthly Budgets page went with classic envelopes, 2026-12-19: money is put into envelopes from
// features/envelopes; entries waiting for a category or an envelope are sorted from features/sort).
import { useQuery } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type ComingUpView = components["schemas"]["ComingUpView"];

/** The Coming up list: what is coming up this month, by day. */
export function useComingDays() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "coming-days"],
    queryFn: () => data(api.GET("/api/views/coming-up")),
  });
}
