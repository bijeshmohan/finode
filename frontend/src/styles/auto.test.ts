import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

// Vitest runs from frontend/. The sheet's tags are violet (--auto).
function rule(file: string, selector: string): string {
  const css = readFileSync(file, "utf8");
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`${selector} not in ${file}`);
  return css.slice(start, css.indexOf("}", start));
}

describe("the sheet's tags", () => {
  it("are violet", () => {
    expect(rule("src/components/entries/Slip.module.css", ".tags a")).toContain("color: var(--auto)");
  });
});
