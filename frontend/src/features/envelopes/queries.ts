// The Envelopes area's server data: the Envelopes page, one envelope's page, and the changes (fill, move, fill several,
// delete a fill or move). Every change refreshes all views.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type EnvelopesView = components["schemas"]["EnvelopesView"];
export type EnvelopeView = components["schemas"]["EnvelopeView"];
export type EnvelopeRow = components["schemas"]["EnvelopeRowRead"];
export type EnvelopeLine = components["schemas"]["EnvelopeLine"];
export type MoveBody = components["schemas"]["EnvelopeMoveCreate"];

export function useEnvelopes() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelopes"],
    queryFn: () => data(api.GET("/api/views/envelopes")),
  });
}

export function useEnvelope(categoryId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "envelope", categoryId],
    queryFn: () =>
      data(api.GET("/api/views/envelope/{category_id}", { params: { path: { category_id: categoryId } } })),
  });
}

function useRefresh() {
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.invalidateQueries({ queryKey: VIEWS });
  };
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

export function useDeleteMove() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (moveId: string) =>
      data(api.DELETE("/api/envelopes/moves/{move_id}", { params: { path: { move_id: moveId } } })),
    onSuccess: refresh,
  });
}
