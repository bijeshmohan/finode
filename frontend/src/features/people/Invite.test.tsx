import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { ids, person } from "./fixtures";
import type { InviteView } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const TOKEN = "t0ken-t0ken-t0ken-t0ken-t0ken-t0ken-t0ken0";

afterEach(() => {
  vi.restoreAllMocks();
});

function sent(fetch: ReturnType<typeof renderApp>["fetch"], path: string) {
  return fetch.mock.calls.find(([r]) => r.method !== "GET" && new URL(r.url).pathname === path)?.[0];
}

describe("inviting a person", () => {
  it("makes a one-time link and sends it with the share sheet or copies it", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { fetch } = renderApp(`/people/${ids.alice}/invite`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [200, person()],
      [`/api/contacts/${ids.alice}/invite`]: [
        201,
        { token: TOKEN, path: `/invite/${TOKEN}`, expires_at: "2026-11-20T10:00:00Z" },
      ],
    });
    expect(await screen.findByRole("heading", { level: 1, name: "Invite Alice to finode" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Make a link" }));
    const field = await screen.findByLabelText("The link for Alice");
    expect(field).toHaveValue(`${window.location.origin}/invite/${TOKEN}`);
    expect(sent(fetch, `/api/contacts/${ids.alice}/invite`)).toBeDefined();
    await userEvent.click(screen.getByRole("button", { name: "Send the link" }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/invite/${TOKEN}`);
    });
  });

  it("says an invite is out, and can stop it", async () => {
    const { fetch } = renderApp(`/people/${ids.alice}/invite`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [
        200,
        person({ link: { state: "invited", expires_at: "2026-11-20T10:00:00Z" } }),
      ],
      [`/api/contacts/${ids.alice}/invite`]: [204, null],
    });
    expect(await screen.findByText(/You invited Alice already/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Stop the invite" }));
    await waitFor(() => {
      expect(sent(fetch, `/api/contacts/${ids.alice}/invite`)?.method).toBe("DELETE");
    });
  });
});

describe("the person's menu", () => {
  it("offers the invite, and unlinking once linked", async () => {
    renderApp(`/people/${ids.alice}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [200, person()],
    });
    await userEvent.click(await screen.findByLabelText("More actions"));
    expect(screen.getByRole("link", { name: "Invite to finode" })).toHaveAttribute(
      "href",
      `/people/${ids.alice}/invite`,
    );
  });

  it("a linked person shows it and can be unlinked", async () => {
    const { fetch } = renderApp(`/people/${ids.alice}`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/people/${ids.alice}`]: [200, person({ link: { state: "linked", expires_at: null } })],
      [`/api/contacts/${ids.alice}/unlink`]: [200, { state: "none", expires_at: null }],
    });
    expect(await screen.findByText("on finode")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("More actions"));
    expect(screen.queryByRole("link", { name: "Invite to finode" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Unlink" }));
    await waitFor(() => {
      expect(sent(fetch, `/api/contacts/${ids.alice}/unlink`)).toBeDefined();
    });
    const call = sent(fetch, `/api/contacts/${ids.alice}/unlink`);
    expect(await call?.clone().json()).toEqual({ block: false });
  });
});

function invite(over: Partial<InviteView> = {}): InviteView {
  return {
    inviter_name: "Ann Rao",
    expires_at: "2026-11-20T10:00:00Z",
    people: [{ id: ids.alice, name: "Annie" }],
    ...over,
  };
}

describe("opening an invite", () => {
  it("links the sender with one of your people", async () => {
    const { fetch } = renderApp(`/invite/${TOKEN}`, {
      ...SIGNED_IN,
      ...INR,
      "/api/invites/open": [200, invite()],
      "/api/invites/accept": [200, { state: "linked", expires_at: null }],
      "/api/views/people": "never",
    });
    expect(await screen.findByRole("heading", { level: 1, name: "Ann Rao invited you" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("choose who Ann Rao is in your people!");
    await userEvent.click(screen.getByRole("button", { name: "Person: Choose…" }));
    await userEvent.click(await screen.findByRole("button", { name: /Annie/ }));
    await userEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/invites/accept")).toBeDefined();
    });
    expect(await sent(fetch, "/api/invites/accept")?.clone().json()).toEqual({
      token: TOKEN,
      contact_id: ids.alice,
      name: null,
    });
    expect(await sent(fetch, "/api/invites/open")?.clone().json()).toEqual({ token: TOKEN });
  });

  it("adds them as a new person when you have nobody to pick", async () => {
    const { fetch } = renderApp(`/invite/${TOKEN}`, {
      ...SIGNED_IN,
      ...INR,
      "/api/invites/open": [200, invite({ people: [] })],
      "/api/invites/accept": [200, { state: "linked", expires_at: null }],
      "/api/views/people": "never",
    });
    expect(await screen.findByLabelText("Name in your people")).toHaveValue("Ann Rao");
    await userEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/invites/accept")).toBeDefined();
    });
    expect(await sent(fetch, "/api/invites/accept")?.clone().json()).toEqual({
      token: TOKEN,
      contact_id: null,
      name: "Ann Rao",
    });
  });

  it("declines quietly, and says when an invite no longer opens", async () => {
    const { fetch } = renderApp(`/invite/${TOKEN}`, {
      ...SIGNED_IN,
      ...INR,
      "/api/invites/open": [200, invite()],
      "/api/invites/decline": [204, null],
      "/api/views/people": "never",
    });
    await userEvent.click(await screen.findByRole("button", { name: "No, thanks" }));
    await waitFor(() => {
      expect(sent(fetch, "/api/invites/decline")).toBeDefined();
    });
  });

  it("an invite that no longer opens says so", async () => {
    renderApp(`/invite/${TOKEN}`, {
      ...SIGNED_IN,
      ...INR,
      "/api/invites/open": [404, { detail: "this invite is not valid any more: ask for a new one!" }],
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("this invite is not valid any more");
  });
});
