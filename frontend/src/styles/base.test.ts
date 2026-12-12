import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

// Vitest runs from frontend/.
const css = readFileSync("src/styles/base.css", "utf8");

describe("base.css", () => {
  it("uses the app's own Inter for text and figures, with tabular digits so amounts line up", () => {
    expect(css).toContain('font-family: "Inter"');
    expect(css).toContain("./fonts/inter.woff2");
    expect(css).not.toContain("IBM Plex");
    expect(css).toContain("var(--font-sans)");
    expect(css).toContain("font-variant-numeric: tabular-nums");
  });

  it("draws the rupee sign from the app's own font, not the phone's", () => {
    expect(css).toContain("U+20B9");
  });

  it("turns motion off for people who ask for less", () => {
    expect(css).toContain("@media (prefers-reduced-motion: reduce)");
  });

  it("takes its colours from the tokens only", () => {
    expect(css).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
  });
});
