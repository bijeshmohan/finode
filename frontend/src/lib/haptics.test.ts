import { afterEach, describe, expect, it, vi } from "vitest";

import { hapticSuccess } from "./haptics";

const lessMotion = (asked: boolean) => {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: asked && query.includes("reduce") }));
};

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "vibrate");
});

describe("the buzz when something is saved", () => {
  it("is one short one where the phone can", () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, "vibrate", { value: vibrate, configurable: true });
    lessMotion(false);
    hapticSuccess();
    expect(vibrate).toHaveBeenCalledExactlyOnceWith(12);
  });

  it("is not given to people who ask for less motion", () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, "vibrate", { value: vibrate, configurable: true });
    lessMotion(true);
    hapticSuccess();
    expect(vibrate).not.toHaveBeenCalled();
  });

  it("is nothing at all on a browser without one", () => {
    expect(() => {
      hapticSuccess();
    }).not.toThrow();
  });
});
