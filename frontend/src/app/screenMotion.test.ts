import { describe, expect, it } from "vitest";

import { screenMotion } from "./screenMotion";

describe("screenMotion", () => {
  it("fades between the pages of the tab bar, either way", () => {
    expect(screenMotion("/tags", "/envelopes", false)).toBe("fade");
    expect(screenMotion("/accounts", "/tags", true)).toBe("fade");
  });

  it("slides a page opened from another in from the right, and Back from the left", () => {
    expect(screenMotion("/accounts", "/accounts/12", false)).toBe("forward");
    expect(screenMotion("/accounts/12", "/accounts", true)).toBe("back");
    expect(screenMotion("/envelopes", "/new", false)).toBe("forward");
  });
});
