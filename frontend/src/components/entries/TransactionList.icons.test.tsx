import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../../test/render";
import { row } from "../../test/transactions";
import { TransactionList } from "./TransactionList";

describe("TransactionList", () => {
  it("leads each row with the icon the server chose, bare in its day card", async () => {
    renderInApp(<TransactionList rows={[row({ icon: "utensils" })]} onOpen={vi.fn()} />);
    const icon = (await screen.findByRole("button", { name: /Swiggy/ })).querySelector("svg");
    expect(icon).toHaveAttribute("data-icon", "utensils");
    expect(icon?.parentElement).toHaveAttribute("data-icon-glyph");
    expect(icon?.parentElement?.className).toMatch(/orangeInk/);
  });
});
