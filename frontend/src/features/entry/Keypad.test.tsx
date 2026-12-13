import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { type Key, Keypad } from "./Keypad";

describe("Keypad", () => {
  it("sends each key, and has no point for a currency without decimals", async () => {
    const keys: Key[] = [];
    const { rerender } = render(<Keypad places={2} onKey={(k) => keys.push(k)} />);
    await userEvent.click(screen.getByRole("button", { name: "4" }));
    await userEvent.click(screen.getByRole("button", { name: "Decimal point" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete a digit" }));
    expect(keys).toEqual(["4", ".", "back"]);
    rerender(<Keypad places={0} onKey={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Decimal point" })).toBeNull();
  });
});
