import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderInApp } from "../../test/render";
import { BudgetRows } from "./BudgetRows";
import { row } from "./fixtures";

describe("BudgetRows", () => {
  it("leads each line with its category's icon", async () => {
    renderInApp(<BudgetRows rows={[row({ icon: "house" })]} month="2026-11" />);
    expect((await screen.findByRole("link", { name: /Rent/ })).querySelector("svg")).not.toBeNull();
  });
});
