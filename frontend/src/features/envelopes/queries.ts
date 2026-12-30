// The Envelopes area's server data: the Envelopes page, one envelope's page, and the changes (fill, move, fill several,
// adding, changing and deleting an envelope). Every change refreshes all views.
import { skipToken, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type EnvelopeView = components["schemas"]["EnvelopeView"];
export type EnvelopeRow = components["schemas"]["EnvelopeRowRead"];
export type EnvelopeLine = components["schemas"]["EnvelopeLine"];
export type MoveBody = components["schemas"]["EnvelopeMoveCreate"];
export type EnvelopeInfo = components["schemas"]["EnvelopeInfo"];
export type EnvelopeCreate = components["schemas"]["EnvelopeCreate"];
export type EnvelopeUpdate = components["schemas"]["EnvelopeUpdate"];

/** An envelope's page in a month (`YYYY-MM`; empty for this one). */
export function useEnvelope(envelopeId: string, month = "") {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelope", envelopeId, month],
    // Another month shows the last one until it is in, so the bars stay where they are; never another envelope.
    placeholderData: (last, of) => (of?.queryKey[2] === envelopeId ? last : undefined),
    queryFn: () =>
      data(
        api.GET("/api/views/envelope/{envelope_id}", {
          params: { path: { envelope_id: envelopeId }, query: month ? { month } : {} },
        }),
      ),
  });
}

/** An envelope's own fields, for its form. */
export function useEnvelopeInfo(envelopeId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelope-info", envelopeId],
    queryFn:
      envelopeId === undefined
        ? skipToken
        : () => data(api.GET("/api/envelopes/{envelope_id}", { params: { path: { envelope_id: envelopeId } } })),
  });
}

/** Add an envelope, change one, or delete it (one with history is closed instead). */
export function useEnvelopeChange() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (
      change:
        | { action: "add"; body: EnvelopeCreate }
        | { action: "update"; id: string; body: EnvelopeUpdate }
        | { action: "delete"; id: string },
    ): Promise<unknown> => {
      if (change.action === "add") return data(api.POST("/api/envelopes/", { body: change.body }));
      const path = { params: { path: { envelope_id: change.id } } };
      if (change.action === "update")
        return data(api.PATCH("/api/envelopes/{envelope_id}", { ...path, body: change.body }));
      return data(api.DELETE("/api/envelopes/{envelope_id}", path));
    },
    onSuccess: refresh,
  });
}

function useRefresh() {
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.invalidateQueries({ queryKey: VIEWS });
  };
}

/** What merging an envelope into another would do (a dry run: nothing changes), once the other is chosen. */
export function useMergePreview(envelopeId: string, into: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelope-merge", envelopeId, into],
    queryFn:
      into === null
        ? skipToken
        : () =>
            data(
              api.POST("/api/envelopes/{envelope_id}/merge", {
                params: { path: { envelope_id: envelopeId }, query: { dry_run: true } },
                body: { into },
              }),
            ),
  });
}

/** Make an envelope part of another; it is gone afterwards, so what was read of it is not asked for again. */
export function useMergeEnvelope() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, into }: { id: string; into: string }) =>
      data(api.POST("/api/envelopes/{envelope_id}/merge", { params: { path: { envelope_id: id } }, body: { into } })),
    onSuccess: async (_, { id }) => {
      await queryClient.invalidateQueries({ queryKey: VIEWS, predicate: (query) => !query.queryKey.includes(id) });
    },
  });
}

/** Fill an envelope, move money between two, or take it back to Unallocated. */
export function useMoveEnvelope() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: MoveBody) => data(api.POST("/api/envelopes/moves", { body })),
    onSuccess: refresh,
  });
}

/** Fill several envelopes from Unallocated in one save. */
export function useFillMany() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (fills: Record<string, string>) => data(api.POST("/api/envelopes/fill", { body: { fills } })),
    onSuccess: refresh,
  });
}
