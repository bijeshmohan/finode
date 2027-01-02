import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

// Vitest runs from frontend/. The tags on an entry's sheet are in the soft blue tint (the owner's choice, 2027-01-02;
// violet on Choose's grey before), so a tag is not taken for the Choose button.
function rule(file: string, selector: string): string {
  const css = readFileSync(file, "utf8");
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`${selector} not in ${file}`);
  return css.slice(start, css.indexOf("}", start));
}

describe("the sheet's tags", () => {
  it("are soft blue, not Choose's grey", () => {
    const file = "src/components/entries/Slip.module.css";
    expect(rule(file, ".tags a")).toContain("color: var(--tint-blue-ink)");
    expect(rule(file, ".tags span")).toContain("background: var(--tint-blue)");
    expect(rule(file, ".choose")).toContain("background: var(--surface-2)");
  });
});
