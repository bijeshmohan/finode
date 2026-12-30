// Settings' changes: the profile (name and currency), signing out and two-step sign-in. The currency changes every amount, so the profile and every view refresh.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type ProfileUpdate = components["schemas"]["ProfileUpdate"];

export function useUpdateProfile() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileUpdate) => data(api.PATCH("/api/profile/", { body })),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["profile"] }),
        queryClient.invalidateQueries({ queryKey: VIEWS }),
      ]);
    },
  });
}

export function useSignOut() {
  const api = useApi();
  return useMutation({ mutationFn: () => data(api.POST("/api/auth/sign-out")) });
}

export function useSignOutOthers() {
  const api = useApi();
  return useMutation({ mutationFn: () => data(api.POST("/api/auth/sign-out-others")) });
}

const TWO_STEP = ["two-step"];

/** Whether signing in asks for a code from an authenticator app. */
export function useTwoStep() {
  const api = useApi();
  return useQuery({ queryKey: TWO_STEP, queryFn: () => data(api.GET("/api/auth/two-step")) });
}

/** A new key for the person's authenticator app, made when the page asks for it and never kept. */
export function useStartTwoStep() {
  const api = useApi();
  return useMutation({ mutationFn: () => data(api.POST("/api/auth/two-step/start")), gcTime: 0 });
}

export function useTurnTwoStep() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    /** With the key's `factorId` it is turned on, without one it is turned off. */
    mutationFn: ({ code, factorId }: { code: string; factorId?: string | undefined }) =>
      factorId
        ? data(api.POST("/api/auth/two-step/on", { body: { code, factor_id: factorId } }))
        : data(api.POST("/api/auth/two-step/off", { body: { code } })),
    onSuccess: (answer) => {
      queryClient.setQueryData(TWO_STEP, { on: answer.on });
    },
  });
}

/** Leaving once signed out (Sign out, Delete my account): off the signed-in pages first, and clear what is held once
 * they are gone (the next tick), so nothing there asks again for what was cleared and the next person to sign in
 * starts from nothing. */
export function useLeaveSignedIn() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return () => {
    void Promise.resolve(navigate("/sign-in", { replace: true })).then(() => {
      setTimeout(() => {
        queryClient.clear();
      }, 0);
    });
  };
}
