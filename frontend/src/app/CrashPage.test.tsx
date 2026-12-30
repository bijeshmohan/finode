import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { reload } from "../hooks/leave";
import { readCrashChoice } from "../lib/crashes";
import { calledPaths, renderApp, SIGNED_IN } from "../test/render";
import { PlainCrashPage } from "./CrashPage";

vi.mock("../hooks/leave", () => ({ reload: vi.fn(), leaveTo: vi.fn() }));
// A page that stops working as it is drawn, somewhere else each time (a report is sent once per place).
let line = 0;
vi.mock("../features/tags/TagsPage", () => ({
  TagsPage: () => {
    const error = new Error("no tag called goa-trip");
    error.stack = `Error: no tag called goa-trip\n    at TagsPage (${window.location.origin}/assets/index-B1x.js:1:${String(line)})`;
    throw error;
  },
}));

const ANSWERS = { ...SIGNED_IN, "/api/crashes": [204, null] as [number, unknown] };

beforeEach(() => {
  line += 1;
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
  vi.mocked(reload).mockClear();
});

describe("a page that stops working", () => {
  it("asks once, and Send turns the reports on, sends this one and reloads", async () => {
    const { fetch } = renderApp("/tags", ANSWERS);
    expect(await screen.findByRole("heading", { name: "This page stopped working" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Tab bar" })).toBeInTheDocument();
    expect(calledPaths(fetch)).not.toContain("/api/crashes");
    await userEvent.click(screen.getByRole("button", { name: "Send and reload" }));
    await waitFor(() => {
      expect(reload).toHaveBeenCalled();
    });
    expect(readCrashChoice()).toBe("on");
    const sent = fetch.mock.calls.map(([request]) => request).find((r) => r.url.endsWith("/api/crashes"));
    const body = await sent?.clone().text();
    expect(body).toContain("TagsPage@/assets/index-B1x.js");
    expect(body).not.toContain("goa-trip");
  });

  it("Reload sends nothing, and finode does not ask again", async () => {
    const { fetch } = renderApp("/tags", ANSWERS);
    await userEvent.click(await screen.findByRole("button", { name: "Reload" }));
    expect(reload).toHaveBeenCalled();
    expect(readCrashChoice()).toBe("off");
    expect(calledPaths(fetch)).not.toContain("/api/crashes");
  });

  it("tells by itself, once, when the reports are on", async () => {
    localStorage.setItem("finode_crash_reports", "on");
    const { fetch } = renderApp("/tags", ANSWERS);
    expect(await screen.findByRole("button", { name: "Reload" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send and reload" })).toBeNull();
    await waitFor(() => {
      expect(calledPaths(fetch).filter((p) => p === "/api/crashes")).toHaveLength(1);
    });
  });

  it("says nothing of an error elsewhere until the reports are on", async () => {
    const { fetch } = renderApp("/settings", ANSWERS);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    const error = new Error("goa-trip");
    error.stack = `Error: goa-trip\n    at tap (${window.location.origin}/assets/index-B1x.js:9:${String(line)})`;
    window.dispatchEvent(new ErrorEvent("error", { error }));
    expect(calledPaths(fetch)).not.toContain("/api/crashes");
    await userEvent.click(screen.getByRole("switch", { name: "Send crash reports" }));
    expect(screen.getByRole("switch", { name: "Send crash reports" })).toBeChecked();
    window.dispatchEvent(new ErrorEvent("error", { error }));
    await waitFor(() => {
      expect(calledPaths(fetch)).toContain("/api/crashes");
    });
  });
});

describe("what is told of an error, and what is not", () => {
  const at = (n: number) =>
    `Error: x\n    at tap (${window.location.origin}/assets/index-B1x.js:${String(n)}:${String(line)})`;
  const crashes = (fetch: ReturnType<typeof renderApp>["fetch"]) =>
    calledPaths(fetch).filter((p) => p === "/api/crashes").length;
  function refuse(reason: unknown) {
    window.dispatchEvent(Object.assign(new Event("unhandledrejection"), { reason }));
  }

  it("a promise that failed is told of once, a lost connection never", async () => {
    localStorage.setItem("finode_crash_reports", "on");
    const { fetch } = renderApp("/settings", ANSWERS);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    refuse(new TypeError("Failed to fetch"));
    // Not finode's own code: an extension's, or a thrown text.
    refuse("thrown text");
    const error = new Error("x");
    error.stack = at(20);
    refuse(error);
    refuse(error);
    await waitFor(() => {
      expect(crashes(fetch)).toBe(1);
    });
  });

  it("a report that cannot be sent is dropped", async () => {
    localStorage.setItem("finode_crash_reports", "on");
    const { fetch } = renderApp("/settings", { ...ANSWERS, "/api/crashes": new TypeError("Failed to fetch") });
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    const error = new Error("x");
    error.stack = at(30);
    refuse(error);
    await waitFor(() => {
      expect(crashes(fetch)).toBe(1);
    });
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
  });
});

describe("a page outside the app's frame that stops working", () => {
  it("says the books are safe and offers to load it again, asking nothing", async () => {
    render(<PlainCrashPage />);
    expect(screen.getByText("Your books are safe.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send and reload" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Reload" }));
    expect(reload).toHaveBeenCalledOnce();
  });
});
