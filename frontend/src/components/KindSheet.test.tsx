import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { KindDot, KindSheet } from "./KindSheet";

describe("what the plus asks first", () => {
  it("picks a kind and closes", async () => {
    const onPick = vi.fn();
    const onClose = vi.fn();
    render(<KindSheet open onClose={onClose} onPick={onPick} />);
    expect(screen.getByText("Hold + to go straight to Expense")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Transfer" }));
    expect(onPick).toHaveBeenCalledExactlyOnceWith("transfer");
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("marks the kind the entry has", () => {
    render(<KindSheet open onClose={vi.fn()} onPick={vi.fn()} current="income" />);
    expect(screen.getByRole("button", { name: "Income" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Tap again to offer every account")).toBeInTheDocument();
    expect(screen.queryByText(/Hold \+/)).toBeNull();
  });

  it("draws each kind's own mark", () => {
    const marks = (["income", "transfer", "expense"] as const).map(
      (kind) => render(<KindDot kind={kind} small />).container.innerHTML,
    );
    expect(new Set(marks).size).toBe(3);
  });
});
