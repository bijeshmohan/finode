import { render } from "@testing-library/react";
import { expect, it } from "vitest";

import { KindDot } from "./KindDot";

it("draws each kind's own mark", () => {
  const marks = (["income", "transfer", "expense"] as const).map(
    (kind) => render(<KindDot kind={kind} />).container.innerHTML,
  );
  expect(new Set(marks).size).toBe(3);
});
