// What is coming up and the entries waiting for a category (the monthly Budgets page went with classic envelopes,
// 2026-12-19: money is put into envelopes from features/envelopes). Every change refreshes all views.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type ComingUpView = components["schemas"]["ComingUpView"];

/** What is coming up this month (the line in the sum behind Ready to assign). */
export function useComingUp(enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "coming-up"],
    queryFn: () => data(api.GET("/api/budget/coming-up")),
    enabled,
  });
}

/** The Coming up list: what is coming up this month, by day. */
export function useComingDays() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "coming-days"],
    queryFn: () => data(api.GET("/api/views/coming-up")),
  });
}

function useRefresh() {
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.invalidateQueries({ queryKey: VIEWS });
  };
}

export type ToCategoriseView = components["schemas"]["ToCategoriseView"];
export type WaitingSummary = components["schemas"]["WaitingSummaryRead"];

/** The entries saved without a category and every category they could take (the Categorise sheet). */
export function useToCategorise(enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "to-categorise"],
    queryFn: () => data(api.GET("/api/views/to-categorise")),
    enabled,
  });
}

/** File an entry under a category. The sheet keeps its own list while open, so only the Envelopes page's card is refreshed here;
 * everything is refreshed when the sheet closes. */
export function useFileEntry() {
  const api = useApi();
  return useMutation({
    mutationFn: ({ transactionId, categoryId }: { transactionId: string; categoryId: string }) =>
      data(
        api.POST("/api/transactions/{transaction_id}/categorise", {
          params: { path: { transaction_id: transactionId } },
          body: { category_id: categoryId },
        }),
      ),
  });
}

/** Refresh every view (after the Categorise sheet closes). */
export function useRefreshViews() {
  return useRefresh();
}
