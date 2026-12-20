// Sorting entries (2026-12-20, docs/developer/categories-and-envelopes.md): an entry's two parts, categories (what the
// money was for) and envelopes (which part of the budget paid), split from its own page, and the To sort list of
// entries that still need either. Every change refreshes all views.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type CategorySplit = components["schemas"]["CategorySplitRead"];
export type EnvelopeSplit = components["schemas"]["EnvelopeSplitRead"];
export type ToSortView = components["schemas"]["ToSortView"];
export type Category = components["schemas"]["CategoryRead"];

/** The entries that still need an envelope or a category, newest first. */
export function useToSort() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "to-sort"],
    queryFn: () => data(api.GET("/api/views/to-sort")),
  });
}

/** The open categories of one kind a split can name (the built-in Uncategorised is the rest, never named). */
export function useCategoryChoices(kind: "expense" | "income", enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "category-choices", kind],
    queryFn: () => data(api.GET("/api/categories/", { params: { query: { kind } } })),
    select: (all: Category[]) => all.filter((c) => !c.system_key && !c.closed_on),
    enabled,
  });
}

export interface Part {
  id: string;
  amount: string;
}

/** Save an entry's whole category split ([] puts it all back on the root, waiting). */
export function useSaveCategories(transactionId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (parts: Part[]) =>
      data(
        api.PUT("/api/transactions/{transaction_id}/categories", {
          params: { path: { transaction_id: transactionId } },
          body: { parts: parts.map((p) => ({ category_id: p.id, amount: p.amount })) },
        }),
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: VIEWS });
    },
  });
}

/** Save an entry's whole envelope split ([] takes it off: it lowers Unallocated and waits). */
export function useSaveEnvelopes(transactionId: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (parts: Part[]) =>
      data(
        api.PUT("/api/envelopes/entries/{transaction_id}", {
          params: { path: { transaction_id: transactionId } },
          body: { parts: parts.map((p) => ({ envelope_id: p.id, amount: p.amount })) },
        }),
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: VIEWS });
    },
  });
}
