import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { type Answers, calledPaths, renderApp } from "../../test/render";

function options(more: object = {}): Answers {
  return {
    "/api/auth/options": [
      200,
      {
        signup_enabled: false,
        reset_enabled: true,
        test_notice: false,
        can_delete_login: true,
        operator_name: "Finode Test",
        support_email: "help@example.com",
        ...more,
      },
    ],
  };
}

describe("the public pages", () => {
  it.each([
    ["/privacy", "Privacy policy"],
    ["/help", "Help"],
    ["/delete-account", "Delete your finode account"],
  ])("%s opens without signing in and says where to write", async (path, title) => {
    const { fetch } = renderApp(path, options());
    expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "help@example.com" })).toHaveAttribute("href", "mailto:help@example.com");
    expect(calledPaths(fetch)).toEqual(["/api/auth/options"]);
  });

  it("the policy names who runs finode", async () => {
    renderApp("/privacy", options());
    expect(await screen.findByText(/finode is run by Finode Test\./)).toBeInTheDocument();
  });

  it("deleting leads straight to the button", async () => {
    renderApp("/delete-account", options());
    expect(await screen.findByRole("link", { name: "Delete my account" })).toHaveAttribute(
      "href",
      "/profile/data#delete-account",
    );
  });

  it("where a sign-in can't be removed by oneself, it says whom to ask", async () => {
    renderApp("/delete-account", options({ can_delete_login: false }));
    expect(await screen.findByText(/ask for it to be deleted/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Delete my account" })).toBeNull();
  });
});
