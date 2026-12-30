// The Contacts pages' server data: the list, a contact's page and one of their entries, and the changes (reversing an
// entry, archiving, restoring, removing, adding and editing a contact, an opening balance). Every change refreshes all
// views.
import { skipToken, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import type { components } from "../../api/schema";
import { VIEWS } from "../../api/views";

export type ContactsView = components["schemas"]["ContactsView"];
export type ContactView = components["schemas"]["ContactView"];
export type ContactEntryView = components["schemas"]["ContactEntryView"];
export type Show = ContactsView["show"];

export function useContacts(show: Show) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "contacts", show],
    queryFn: () => data(api.GET("/api/views/contacts", { params: { query: { show } } })),
  });
}

export function useContact(contactId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "contact", contactId],
    queryFn: () => data(api.GET("/api/views/contacts/{contact_id}", { params: { path: { contact_id: contactId } } })),
  });
}

export function useContactEntry(contactId: string, transactionId: string) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "contact-entry", contactId, transactionId],
    queryFn: () =>
      data(
        api.GET("/api/views/contacts/{contact_id}/entries/{transaction_id}", {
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
    onSuccess: (_answer, transactionId) => refresh([...VIEWS, "contact-entry", contactId, transactionId]),
  });
}

export type ContactAction = "archive" | "restore" | "remove";

export function useContactAction(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (action: ContactAction): Promise<"deleted" | "archived" | "restored"> => {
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
    // A removed contact's page is not asked for again (it would answer "not found" before the list opens).
    onSuccess: (outcome) => refresh(outcome === "deleted" ? [...VIEWS, "contact", contactId] : undefined),
  });
}

export type OpeningFormView = components["schemas"]["OpeningFormView"];
export type ContactCreate = components["schemas"]["ContactCreate"];
export type ContactUpdate = components["schemas"]["ContactUpdate"];
export type OpeningCreate = components["schemas"]["OpeningBalanceCreate"];
export type OpeningUpdate = components["schemas"]["OpeningBalanceUpdate"];

/** A contact's details, for the form that edits them. */
export function useContactDetails(contactId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: [...VIEWS, "contact-details", contactId ?? ""],
    queryFn:
      contactId === undefined
        ? skipToken
        : () => data(api.GET("/api/contacts/{contact_id}", { params: { path: { contact_id: contactId } } })),
    staleTime: 0,
  });
}

export function useAddContact() {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: ContactCreate) => data(api.POST("/api/contacts/", { body })),
    onSuccess: () => refresh(),
  });
}

export function useUpdateContact(contactId: string) {
  const api = useApi();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: ContactUpdate) =>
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
        api.GET("/api/views/contacts/{contact_id}/forgive", {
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
