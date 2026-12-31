import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { ColourPicker } from "./ColourPicker";

function Field({ start = null, icon = null }: { start?: string | null; icon?: string | null }) {
  const [value, setValue] = useState<string | null>(start);
  return <ColourPicker tints={["amber", "rose", "teal"]} value={value} icon={icon} onChange={setValue} />;
}
const chosen = () => screen.getByRole("radio", { checked: true }).getAttribute("aria-label");

describe("a category's colour", () => {
  it("is the icon's own until one is picked", async () => {
    render(<Field icon="gift" />);
    expect(chosen()).toMatch(/^Automatic \(\w+\)$/);
    await userEvent.click(screen.getByRole("radio", { name: "Rose" }));
    expect(chosen()).toBe("Rose");
  });

  it("the arrow keys go through the colours and round, the focus with them", async () => {
    render(<Field start="amber" />);
    screen.getByRole("radio", { name: "Amber" }).focus();
    await userEvent.keyboard("x{ArrowRight}");
    expect(chosen()).toBe("Rose");
    expect(screen.getByRole("radio", { name: "Rose" })).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}{ArrowLeft}");
    expect(chosen()).toMatch(/^Automatic/);
    // A colour this build has no name for is said as the server names it.
    await userEvent.keyboard("{ArrowLeft}");
    expect(chosen()).toBe("teal");
    await userEvent.keyboard("{ArrowDown}");
    expect(chosen()).toMatch(/^Automatic/);
  });
});
