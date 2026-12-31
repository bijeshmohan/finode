// The app's start: what index.html must have, and how a new version is put in.
import { act, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { updateWhenHidden } from "./app/update";

interface Registration {
  onNeedRefresh: () => void;
  onRegisterError: (error: unknown) => void;
}

const { registerSW, updateSW } = vi.hoisted(() => {
  const updateSW = vi.fn(() => Promise.resolve());
  return { updateSW, registerSW: vi.fn<(options: unknown) => typeof updateSW>(() => updateSW) };
});
vi.mock("virtual:pwa-register", () => ({ registerSW }));
vi.mock("./app/update", () => ({ updateWhenHidden: vi.fn() }));

beforeEach(() => {
  vi.resetModules();
  registerSW.mockClear();
  document.body.innerHTML = "";
});

describe("starting finode", () => {
  it("draws the app in index.html's root, and puts a new version in only once the page is left", async () => {
    // Outside a browser an address needs its site.
    vi.stubGlobal(
      "Request",
      class extends Request {
        constructor(input: RequestInfo | URL, init?: RequestInit) {
          super(typeof input === "string" ? new URL(input, window.location.origin) : input, init);
        }
      },
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "missing" }), { status: 401 }))),
    );
    document.body.innerHTML = '<div id="root"></div>';
    await act(() => import("./main"));
    expect(await screen.findByText("Sign in to your ledger.")).toBeInTheDocument();

    const registration = registerSW.mock.calls[0]?.[0] as Registration;
    registration.onNeedRefresh();
    expect(updateSW).not.toHaveBeenCalled();
    vi.mocked(updateWhenHidden).mock.calls[0]?.[0]();
    expect(updateSW).toHaveBeenCalledWith(true);
    // The app works online without its service worker.
    expect(() => {
      registration.onRegisterError(new Error("no service workers here"));
    }).not.toThrow();
    vi.unstubAllGlobals();
  });

  it("says what is wrong when the page has nowhere to draw", async () => {
    await expect(import("./main")).rejects.toThrow("index.html has no #root element");
  });
});
