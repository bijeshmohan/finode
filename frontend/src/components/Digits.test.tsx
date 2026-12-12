import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Digits } from "./Digits";

describe("Digits", () => {
  it("keeps the real text, so the figure reads and copies as ever", () => {
    const { container } = render(<Digits text="1,870.50" />);
    expect(container.textContent).toBe("1,870.50");
  });

  it("sets each digit's column to the digit, and leaves separators alone", () => {
    const { container } = render(<Digits text="2,340" />);
    const rolled = [...container.querySelectorAll<HTMLElement>("span[style]")];
    expect(rolled.map((span) => span.style.getPropertyValue("--d"))).toEqual(["2", "3", "4", "0"]);
    expect(container.querySelectorAll("span:not([style])")).toHaveLength(1);
  });
});
