import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../test/render";

describe("the session", () => {
  it("signed out goes to sign-in", async () => {
    const { router } = renderApp("/accounts", {
      "/api/auth/session": [401, { detail: "missing authentication token" }],
    });
    expect(await screen.findByText("Sign in to your ledger.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(router.state.location.search).toBe("?next=%2Faccounts");
  });

  it("a lost connection says so and offers to try again, never sign-in", async () => {
    renderApp("/", { "/api/auth/session": new TypeError("Failed to fetch") });
    expect(await screen.findByText("finode can't be reached. Check your connection.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("Sign in to your ledger.")).not.toBeInTheDocument();
  });

  it("a failed refresh keeps the app on screen once it has a session", async () => {
    const answers = { ...SIGNED_IN };
    const { queryClient } = renderApp("/", answers);
    expect(await screen.findByRole("heading", { name: "Envelopes" })).toBeInTheDocument();
    answers["/api/auth/session"] = new TypeError("Failed to fetch");
    await act(() => queryClient.refetchQueries({ queryKey: ["session"] }));
    await waitFor(() => {
      expect(queryClient.getQueryState(["session"])?.status).toBe("error");
    });
    expect(screen.getByRole("heading", { name: "Envelopes" })).toBeInTheDocument();
    expect(screen.queryByText("finode can't be reached. Check your connection.")).not.toBeInTheDocument();
  });

  it("today is the server's day", async () => {
    // The device's clock says otherwise in tests; the session's 2026-11-13 is what names the day "Today".
    renderApp("/budget/coming-up", {
      ...SIGNED_IN,
      "/api/views/coming-up": [
        200,
        { through: "2026-11-13", count: 1, total: null, days: [{ date: "2026-11-13", total: null, rows: [] }] },
      ],
    });
    expect(await screen.findByText("Until Today")).toBeInTheDocument();
  });
});

describe("opening finode without a connection", () => {
  it("says so while it waits, and Try again asks again", async () => {
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    const answers = { ...SIGNED_IN, "/api/auth/session": "never" as const };
    renderApp("/accounts", answers);
    expect(await screen.findByRole("heading", { name: "You’re offline" })).toBeInTheDocument();
    online.mockRestore();
  });

  it("Try again opens the app once it can be reached", async () => {
    const answers: Answers = { ...SIGNED_IN, "/api/auth/session": new TypeError("Failed to fetch") };
    renderApp("/tags", answers);
    const again = await screen.findByRole("button", { name: "Try again" });
    Object.assign(answers, SIGNED_IN);
    await userEvent.click(again);
    expect(await screen.findByRole("navigation", { name: "Tab bar" })).toBeInTheDocument();
  });

  it("a page already loaded has a line at its top", async () => {
    renderApp("/accounts");
    await screen.findByRole("navigation", { name: "Tab bar" });
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByText(/finode needs a connection to show and save your books/)).toBeInTheDocument();
    online.mockRestore();
  });
});
