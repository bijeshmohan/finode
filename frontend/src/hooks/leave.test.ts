import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { leaveTo, reload } from "./leave";

// jsdom loads no pages, and its own location cannot be watched: one that only says what it was asked.
const location = { assign: vi.fn(), reload: vi.fn() };

beforeEach(() => {
  vi.stubGlobal("window", { location });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("leaving the page", () => {
  it("goes to the address given", () => {
    leaveTo("https://assistant.example/back?code=1");
    expect(location.assign).toHaveBeenCalledExactlyOnceWith("https://assistant.example/back?code=1");
  });

  it("reload loads the page again", () => {
    reload();
    expect(location.reload).toHaveBeenCalledOnce();
  });
});
