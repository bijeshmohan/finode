import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ApiError } from "../../api/client";

import { type Answers, calledPaths, renderApp, SIGNED_IN } from "../../test/render";
import { UNREACHABLE } from "../../api/messages";

const OPTIONS_OFF: Answers = {
  "/api/auth/options": [200, { signup_enabled: false, reset_enabled: false, test_notice: false }],
};

async function signIn(password = "secret") {
  await userEvent.type(await screen.findByLabelText("Email"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("signing in", () => {
  it("shows the form with today's words", async () => {
    renderApp("/sign-in", OPTIONS_OFF);
    expect(await screen.findByText("Sign in to your ledger.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("autocomplete", "username");
    expect(screen.getByLabelText("Password")).toHaveAttribute("autocomplete", "current-password");
  });

  it("a wrong password shows the server's message", async () => {
    renderApp("/sign-in", {
      ...OPTIONS_OFF,
      "/api/auth/sign-in": [401, { detail: { message: "Invalid email or password.", code: null } }],
    });
    await signIn();
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("too many attempts shows the wait, and the button works again", async () => {
    const wait = "Too many sign-in attempts. Try again in 15 minutes.";
    renderApp("/sign-in", { ...OPTIONS_OFF, "/api/auth/sign-in": [429, { detail: { message: wait, code: null } }] });
    await signIn();
    expect(await screen.findByRole("alert")).toHaveTextContent(wait);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("a lost connection says so", async () => {
    renderApp("/sign-in", { ...OPTIONS_OFF, "/api/auth/sign-in": new TypeError("Failed to fetch") });
    await signIn();
    expect(await screen.findByRole("alert")).toHaveTextContent(UNREACHABLE);
  });

  it("the button is disabled while signing in, so it cannot send twice", async () => {
    const { fetch } = renderApp("/sign-in", { ...OPTIONS_OFF, "/api/auth/sign-in": "never" });
    await signIn();
    const button = screen.getByRole("button", { name: "Sign in" });
    expect(button).toBeDisabled();
    await userEvent.click(button);
    expect(calledPaths(fetch).filter((p) => p === "/api/auth/sign-in")).toHaveLength(1);
  });

  it("success goes where you were going", async () => {
    renderApp("/sign-in?next=%2Faccounts", { ...SIGNED_IN, ...OPTIONS_OFF, "/api/auth/sign-in": [204, null] });
    await signIn();
    expect(await screen.findByRole("heading", { name: "Accounts" })).toBeInTheDocument();
  });

  it("success never leaves the app, whatever next says", async () => {
    const { router } = renderApp("/sign-in?next=%2F%2Fevil.example", {
      ...SIGNED_IN,
      ...OPTIONS_OFF,
      "/api/auth/sign-in": [204, null],
    });
    await signIn();
    expect(await screen.findByRole("heading", { name: "Envelopes" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/envelopes");
  });

  it("the links follow what the server offers", async () => {
    renderApp("/sign-in", OPTIONS_OFF);
    await screen.findByText("Sign in to your ledger.");
    expect(screen.queryByRole("link", { name: "Forgot your password?" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Create an account" })).not.toBeInTheDocument();
  });

  it("offers forgotten password and sign-up when they are on", async () => {
    renderApp("/sign-in", {
      "/api/auth/options": [200, { signup_enabled: true, reset_enabled: true, test_notice: false }],
    });
    expect(await screen.findByRole("link", { name: "Forgot your password?" })).toHaveAttribute("href", "/forgot");
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute("href", "/sign-up");
  });

  it("an account just made says so", async () => {
    renderApp("/sign-in?created=1", OPTIONS_OFF);
    expect((await screen.findByText("Account created. Please sign in.")).closest('[role="status"]')).not.toBeNull();
  });

  it("the old address still works", async () => {
    const { router } = renderApp("/login?next=%2Fbudget", OPTIONS_OFF);
    await screen.findByText("Sign in to your ledger.");
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(router.state.location.search).toBe("?next=%2Fbudget");
  });

  it("after a session ended, signing in lands signed in (nothing of the old session is kept)", async () => {
    renderApp(
      "/sign-in?next=%2Faccounts",
      { ...SIGNED_IN, ...OPTIONS_OFF, "/api/auth/sign-in": [204, null] },
      (queryClient) => {
        // What the cache holds after a refresh found the session gone: the old session and a 401.
        queryClient.setQueryData(["session"], { email: "old@example.com", today: "2026-11-13" });
        queryClient
          .getQueryCache()
          .find({ queryKey: ["session"] })
          ?.setState({ status: "error", error: new ApiError(401, "missing authentication token") });
        queryClient.setQueryData(["accounts"], ["the previous contact's accounts"]);
      },
    );
    await signIn();
    expect(await screen.findByRole("heading", { name: "Accounts" })).toBeInTheDocument();
  });

  it("with two-step sign-in it asks for the code, then goes on", async () => {
    let tries = 0;
    const { fetch, router } = renderApp("/sign-in?next=/accounts", {
      ...SIGNED_IN,
      ...OPTIONS_OFF,
      "/api/auth/sign-in": [403, { detail: { message: "Type the code.", code: "code-needed" } }],
      "/api/auth/sign-in/code": () =>
        ++tries === 1 ? [400, { detail: { message: "That code isn't right.", code: "code-wrong" } }] : [204, null],
    });
    await signIn();
    const field = await screen.findByLabelText("Code");
    expect(field).toHaveAttribute("autocomplete", "one-time-code");
    const button = screen.getByRole("button", { name: "Sign in" });
    await userEvent.type(field, "12a34");
    expect(button).toBeDisabled();
    await userEvent.type(field, "56");
    await userEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("That code isn't right.");
    await userEvent.click(button);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/accounts");
    });
    const sent = fetch.mock.calls.filter(([r]) => new URL(r.url).pathname === "/api/auth/sign-in/code");
    expect(await sent[0]?.[0].clone().json()).toEqual({ code: "123456" });
  });

  it("says who can help without the authenticator app, and goes back to the password", async () => {
    renderApp("/sign-in", {
      ...OPTIONS_OFF,
      "/api/auth/sign-in": [403, { detail: { message: "Type the code.", code: "code-needed" } }],
    });
    await signIn();
    await userEvent.click(await screen.findByRole("button", { name: "I can't get a code" }));
    expect(screen.getByText(/only the person who runs this finode/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });
});

describe("a code that is asked for while signing in", () => {
  async function signInWith(code: string, more: Answers = {}) {
    const app = renderApp("/sign-in", {
      "/api/auth/options": [
        200,
        { signup_enabled: false, reset_enabled: false, test_notice: false, support_email: null },
      ],
      "/api/auth/sign-in": [403, { detail: { message: "Type the code.", code } }],
      ...more,
    });
    await userEvent.type(await screen.findByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const field = await screen.findByLabelText("Code");
    return { ...app, field };
  }

  it("the emailed one can be left, with no old refusal on the form", async () => {
    await signInWith("email-not-confirmed");
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByLabelText("Password")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("the app's is not sent half typed, and without an address to write to only says who can help", async () => {
    const { fetch, field } = await signInWith("code-needed");
    await userEvent.type(field, "123");
    const form = field.closest("form");
    if (!form) throw new Error("no form");
    fireEvent.submit(form);
    expect(fetch.mock.calls.some(([r]) => r.url.endsWith("/sign-in/code"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "I can't get a code" }));
    expect(screen.getByText(/only the person who runs this finode can let you in/)).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("with an address to write to, it is there", async () => {
    await signInWith("code-needed", {
      "/api/auth/options": [
        200,
        { signup_enabled: false, reset_enabled: false, test_notice: false, support_email: "help@example.com" },
      ],
    });
    await userEvent.click(screen.getByRole("button", { name: "I can't get a code" }));
    expect(screen.getByRole("link", { name: "help@example.com" })).toHaveAttribute("href", "mailto:help@example.com");
  });
});
