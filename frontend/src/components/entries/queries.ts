// One entry's server data, for every screen that lists entries: its details, deleting it, and splitting it across
// categories (what the money was for) and envelopes (which part of the budget paid). Every change refreshes all views.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";
import { useToast } from "../../hooks/toast";

export type Row = components["schemas"]["RowRead"];
export type DayTotal = components["schemas"]["DayTotal"];
export type Details = components["schemas"]["TransactionDetails"];
export type TransactionsView = components["schemas"]["TransactionsView"];
export type CategorySplit = components["schemas"]["CategorySplitRead"];
export type EnvelopeSplit = components["schemas"]["EnvelopeSplitRead"];
export type Category = components["schemas"]["CategoryRead"];
export function useTransactionDetails(id: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "transaction", id],
    queryFn: () =>
      data(api.GET("/api/views/transactions/{transaction_id}", { params: { path: { transaction_id: id } } })),
  });
}

export function useDeleteTransaction() {
  const api = useApi();
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (id: string) =>
      data(api.DELETE("/api/transactions/{transaction_id}", { params: { path: { transaction_id: id } } })),
    onSuccess: async (_answer, id) => {
      toast("Transaction deleted");
      // The deleted entry's own details are gone: dropped, not asked for again (that would answer "not found").
      queryClient.removeQueries({ queryKey: [...VIEWS, "transaction", id] });
      // Nor is its edit screen's view asked for again: a "not found" there would swap the screen for the error before
      // it can go back, however long the other views take to refresh.
      const editing = (key: readonly unknown[]) =>
        key[1] === "entry-form" && (key[2] as { transaction_id?: string } | undefined)?.transaction_id === id;
      await queryClient.invalidateQueries({ queryKey: VIEWS, predicate: (query) => !editing(query.queryKey) });
    },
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
