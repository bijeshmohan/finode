// The Add screen's server data: where the form starts and what its pickers offer, and saving.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components, operations } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type EntryFormView = components["schemas"]["EntryFormView"];
export type EntryBody = components["schemas"]["EntryForm"];
export type FormQuery = NonNullable<operations["entry_form_api_views_entry_form_get"]["parameters"]["query"]>;

export function useEntryForm(query: FormQuery) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "entry-form", query],
    queryFn: () => data(api.GET("/api/views/entry-form", { params: { query } })),
    staleTime: 0,
  });
}

/** Save a new entry, or change `transactionId`; every view is refreshed afterwards. */
export function useSaveEntry(transactionId: string | undefined) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: EntryBody) =>
      transactionId
        ? data(api.PUT("/api/entries/{transaction_id}", { params: { path: { transaction_id: transactionId } }, body }))
        : data(api.POST("/api/entries", { body })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: VIEWS });
    },
  });
}

export type SharePreviewAsk = components["schemas"]["SharePreviewAsk"];

/** What the Split would do, as typed so far: asked 400 ms after the last change, and not at all without an amount.
 * `fresh`: whether the answer is for what is typed now. */
export function useFreshPreview(ask: SharePreviewAsk | null) {
  const api = useApi();
  const [asked, setAsked] = useState(ask);
  const wanted = JSON.stringify(ask);
  useEffect(() => {
    const timer = setTimeout(() => {
      setAsked(JSON.parse(wanted) as SharePreviewAsk | null);
    }, 400);
    return () => {
      clearTimeout(timer);
    };
  }, [wanted]);
  const query = useQuery({
    queryKey: [...VIEWS, "share-preview", asked],
    queryFn: () => {
      /* v8 ignore next -- @preserve: `enabled` keeps it from asking */
      if (asked === null) throw new Error("nothing to preview");
      return data(api.POST("/api/views/entry-share-preview", { body: asked }));
    },
    enabled: asked !== null,
    retry: false,
  });
  return { query, fresh: JSON.stringify(asked) === wanted };
}

export function useSharePreview(ask: SharePreviewAsk | null) {
  return useFreshPreview(ask).query;
}
