import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, calledPaths, renderApp, SIGNED_IN } from "../../test/render";
import { requests } from "../../test/sent";

const KEY = {
  factor_id: "f-1",
  secret: "JBSWY3DPEHPK3PXP",
  uri: "otpauth://totp/finode:ada@example.com?secret=JBSWY3DPEHPK3PXP",
  qr_path: "M0 0h1v1h-1z",
  qr_size: 29,
};

function open(on: boolean, more: Answers = {}) {
  return renderApp("/profile/two-step", {
    ...SIGNED_IN,
    "/api/auth/two-step": [200, { on }],
    "/api/auth/two-step/start": [200, KEY],
    ...more,
  });
}

describe("Two-step sign-in", () => {
  it("shows the key and turns on with the first code", async () => {
    const { fetch } = open(false, { "/api/auth/two-step/on": [200, { on: true, session: null }] });
    expect(await screen.findByRole("img", { name: "The code to scan" })).toBeInTheDocument();
    expect(screen.getByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open it in an app on this device" })).toHaveAttribute("href", KEY.uri);
    await userEvent.type(screen.getByLabelText("The code it shows"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByText("Two-step sign-in is on")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    const call = fetch.mock.calls.find(([r]) => new URL(r.url).pathname === "/api/auth/two-step/on");
    expect(await call?.[0].clone().json()).toEqual({ code: "123456", factor_id: "f-1" });
    expect(calledPaths(fetch).filter((path) => path === "/api/auth/two-step/start")).toHaveLength(1);
  });

  it("a wrong code says so and the key stays", async () => {
    open(false, {
      "/api/auth/two-step/on": [400, { detail: { message: "That code isn't right.", code: "code-wrong" } }],
    });
    await userEvent.type(await screen.findByLabelText("The code it shows"), "111111");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That code isn't right.");
    expect(screen.getByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
  });

  it("turns off with a code, and makes no key while it is on", async () => {
    const { fetch } = open(true, { "/api/auth/two-step/off": [200, { on: false, session: null }] });
    await userEvent.type(await screen.findByLabelText("The code it shows"), "123456");
    expect(calledPaths(fetch)).not.toContain("/api/auth/two-step/start");
    await userEvent.click(screen.getByRole("button", { name: "Turn off" }));
    expect(await screen.findByText("Two-step sign-in is off")).toBeInTheDocument();
  });
});

describe("what can go wrong with two-step sign-in", () => {
  const starts = (fetch: ReturnType<typeof open>["fetch"]) =>
    requests(fetch, "POST", "/api/auth/two-step/start").length;

  it("a key that could not be made is asked for again", async () => {
    let asked = 0;
    open(false, {
      "/api/auth/two-step/start": () => {
        asked += 1;
        return asked === 1 ? [500, { detail: "Not now." }] : [200, KEY];
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
  });

  it("a key that went stale is made anew", async () => {
    const { fetch } = open(false, {
      "/api/auth/two-step/on": [409, { detail: { message: "Start again.", code: "start-again" } }],
    });
    await userEvent.type(await screen.findByLabelText("The code it shows"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => {
      expect(starts(fetch)).toBe(2);
    });
  });

  it("an answer that it is still on says so and stays", async () => {
    const { router } = open(true, { "/api/auth/two-step/off": [200, { on: true, session: null }] });
    await userEvent.type(await screen.findByLabelText("The code it shows"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Turn off" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("It could not be turned off just now.");
    expect(router.state.location.pathname).toBe("/profile/two-step");
  });

  it("half a code is not sent", async () => {
    const { fetch } = open(true);
    const field = await screen.findByLabelText("The code it shows");
    await userEvent.type(field, "123");
    const form = field.closest("form");
    if (!form) throw new Error("no form");
    fireEvent.submit(form);
    expect(requests(fetch, "POST", "/api/auth/two-step/off")).toHaveLength(0);
  });
});
