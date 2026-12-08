// The People pages' server data: the list, a person's page and one of their entries, and the changes (reversing an
// entry, archiving, restoring, removing, adding and editing a person, an opening balance). Every change refreshes all
// views.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type PeopleView = components["schemas"]["PeopleView"];
export type PersonView = components["schemas"]["PersonView"];
export type PersonEntryView = components["schemas"]["PersonEntryView"];
export type Show = PeopleView["show"];

export function usePeople(show: Show) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "people", show],
    queryFn: () => data(api.GET("/api/views/people", { params: { query: { show } } })),
  });
}

export function usePerson(contactId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "person", contactId],
    queryFn: () => data(api.GET("/api/views/people/{contact_id}", { params: { path: { contact_id: contactId } } })),
  });
}

export function usePersonEntry(contactId: string, transactionId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "person-entry", contactId, transactionId],
    queryFn: () =>
      data(
        api.GET("/api/views/people/{contact_id}/entries/{transaction_id}", {
          params: { path: { contact_id: contactId, transaction_id: transactionId } },
        }),
      ),
  });
}

/** Refresh every view, but not `skip` (a view whose subject is gone: asking again would answer "not found"). */
function useRefresh() {
  const queryClient = useQueryClient();
  return async (skip?: readonly unknown[]) => {
    const gone = (key: readonly unknown[]) => skip?.every((part, i) => key[i] === part) ?? false;
    await queryClient.invalidateQueries({ queryKey: VIEWS, predicate: (query) => !gone(query.queryKey) });
  };
}

export function useReverseEntry(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (transactionId: string) =>
      data(
        api.POST("/api/contacts/{contact_id}/entries/{transaction_id}/reverse", {
          params: { path: { contact_id: contactId, transaction_id: transactionId } },
        }),
      ),
    onSuccess: (_answer, transactionId) => refresh([...VIEWS, "person-entry", contactId, transactionId]),
  });
}

export type PersonAction = "archive" | "restore" | "remove";

export function usePersonAction(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (action: PersonAction): Promise<"deleted" | "archived" | "restored"> => {
      const path = { contact_id: contactId };
      if (action === "remove") {
        const done = await data(api.DELETE("/api/contacts/{contact_id}", { params: { path } }));
        return done.outcome;
      }
      if (action === "archive") {
        await data(api.POST("/api/contacts/{contact_id}/archive", { params: { path } }));
        return "archived";
      }
      await data(api.POST("/api/contacts/{contact_id}/restore", { params: { path } }));
      return "restored";
    },
    // A removed person's page is not asked for again (it would answer "not found" before the list opens).
    onSuccess: (outcome) => refresh(outcome === "deleted" ? [...VIEWS, "person", contactId] : undefined),
  });
}

export type OpeningFormView = components["schemas"]["OpeningFormView"];
export type PersonCreate = components["schemas"]["ContactCreate"];
export type PersonUpdate = components["schemas"]["ContactUpdate"];
export type OpeningCreate = components["schemas"]["OpeningBalanceCreate"];
export type OpeningUpdate = components["schemas"]["OpeningBalanceUpdate"];

/** A person's details, for the form that edits them. */
export function usePersonDetails(contactId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "person-details", contactId ?? ""],
    queryFn: () => data(api.GET("/api/contacts/{contact_id}", { params: { path: { contact_id: contactId ?? "" } } })),
    enabled: contactId !== undefined,
    staleTime: 0,
  });
}

export function useAddPerson() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: PersonCreate) => data(api.POST("/api/contacts/", { body })),
    onSuccess: () => refresh(),
  });
}

export function useUpdatePerson(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: PersonUpdate) =>
      data(api.PATCH("/api/contacts/{contact_id}", { params: { path: { contact_id: contactId } }, body })),
    onSuccess: () => refresh(),
  });
}

export function useOpeningForm(contactId: string, transactionId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "opening-form", contactId, transactionId ?? ""],
    queryFn: () =>
      data(
        api.GET("/api/views/opening-form", {
          params: { query: { contact_id: contactId, ...(transactionId ? { transaction_id: transactionId } : {}) } },
        }),
      ),
    staleTime: 0,
  });
}

export function useAddOpening(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: OpeningCreate) =>
      data(
        api.POST("/api/contacts/{contact_id}/opening-balance", { params: { path: { contact_id: contactId } }, body }),
      ),
    onSuccess: () => refresh(),
  });
}

export function useUpdateOpening(transactionId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: OpeningUpdate) =>
      data(api.PATCH("/api/transfers/{transaction_id}", { params: { path: { transaction_id: transactionId } }, body })),
    onSuccess: () => refresh(),
  });
}

export type ForgiveFormView = components["schemas"]["ForgiveFormView"];
export type ForgiveCreate = components["schemas"]["ForgiveCreate"];

export function useForgiveForm(contactId: string, outside = false) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "forgive-form", contactId, outside],
    queryFn: () =>
      data(
        api.GET("/api/views/people/{contact_id}/forgive", {
          params: { path: { contact_id: contactId }, query: { outside } },
        }),
      ),
    staleTime: 0,
  });
}

export function useForgive(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: ForgiveCreate) =>
      data(api.POST("/api/contacts/{contact_id}/forgive", { params: { path: { contact_id: contactId } }, body })),
    onSuccess: () => refresh(),
  });
}

export type LinkStatus = components["schemas"]["LinkStatus"];
export type InviteView = components["schemas"]["InviteView"];
export type InviteAnswer = components["schemas"]["InviteAnswer"];

/** A new one-time invite to link a person with themselves on finode (it replaces their open one). */
export function useMakeInvite(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: () =>
      data(api.POST("/api/contacts/{contact_id}/invite", { params: { path: { contact_id: contactId } } })),
    onSuccess: () => refresh(),
  });
}

export type LinkAction = "cancel" | "unlink" | "unlink-block" | "unblock";

/** Stopping an invite, unlinking (and blocking), lifting a block. */
export function useLinkAction(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (action: LinkAction): Promise<void> => {
      const params = { path: { contact_id: contactId } };
      if (action === "cancel") await data(api.DELETE("/api/contacts/{contact_id}/invite", { params }));
      else if (action === "unblock") await data(api.POST("/api/contacts/{contact_id}/unblock", { params }));
      else
        await data(
          api.POST("/api/contacts/{contact_id}/unlink", { params, body: { block: action === "unlink-block" } }),
        );
    },
    onSuccess: () => refresh(),
  });
}

/** What an invite shows the person who opens it. The token travels in the body, so it stays out of the server's logs. */
export function useOpenInvite(token: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "invite", token],
    queryFn: () => data(api.POST("/api/invites/open", { body: { token } })),
    retry: false,
    staleTime: 0,
  });
}

export function useAnswerInvite(token: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (answer: { accept: true; contact_id?: string; name?: string } | { accept: false }) => {
      if (!answer.accept) {
        await data(api.POST("/api/invites/decline", { body: { token } }));
        return;
      }
      await data(
        api.POST("/api/invites/accept", {
          body: { token, contact_id: answer.contact_id ?? null, name: answer.name ?? null },
        }),
      );
    },
    onSuccess: () => refresh([...VIEWS, "invite", token]),
  });
}

export type ProposalRead = components["schemas"]["ProposalRead"];
export type ProposalFormView = components["schemas"]["ProposalFormView"];

/** Send a bill shared with this person alone to them on finode. */
export function useSendBill(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (transactionId: string) =>
      data(
        api.POST("/api/contacts/{contact_id}/proposals", {
          params: { path: { contact_id: contactId } },
          body: { transaction_id: transactionId },
        }),
      ),
    onSuccess: () => refresh(),
  });
}

/** Bills linked people sent you, waiting for your answer. */
export function useWaitingBills() {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "waiting-bills"],
    queryFn: () => data(api.GET("/api/proposals")),
  });
}

export function useProposalForm(proposalId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "proposal-form", proposalId],
    queryFn: () => data(api.GET("/api/views/proposal-form", { params: { query: { proposal_id: proposalId } } })),
    retry: false,
    staleTime: 0,
  });
}

export function useAnswerBill(proposalId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (
      answer: { accept: true; category_id: string; account_id: string | null } | { accept: false },
    ): Promise<void> => {
      if (!answer.accept) {
        await data(api.POST("/api/proposals/decline", { body: { proposal_id: proposalId } }));
        return;
      }
      await data(
        api.POST("/api/proposals/accept", {
          body: { proposal_id: proposalId, category_id: answer.category_id, account_id: answer.account_id },
        }),
      );
    },
    onSuccess: () => refresh([...VIEWS, "proposal-form", proposalId]),
  });
}
