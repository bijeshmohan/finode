import { describe, expect, it } from "vitest";

import { cleanTag, isTag, tagProblem } from "./tags";

describe("tags", () => {
  it("cleans what was typed into a tag's one form", () => {
    expect(cleanTag(" #Goa Trip ")).toBe("goa-trip");
  });

  it("holds the owner's rules", () => {
    for (const good of ["goa-trip", "diwali-2025", "a", "x1"]) expect(isTag(good)).toBe(true);
    expect(tagProblem("2026-goa")).toBe("A tag starts with a letter");
    expect(tagProblem("-goa")).toBe("A tag starts with a letter");
    expect(tagProblem("goa_trip")).toBe("Only letters, digits and hyphens");
    expect(tagProblem("goa--trip")).toBe("No two hyphens together");
    expect(tagProblem("goa-")).toBe("A tag can't end with a hyphen");
    expect(tagProblem("a".repeat(31))).toBe("Up to 30 letters");
    expect(tagProblem("")).toBeNull();
    expect(isTag("")).toBe(false);
  });
});
