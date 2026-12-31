import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { entry } from "../../test/accounts";
import { renderInApp } from "../../test/render";
import { RegisterList } from "./RegisterList";
import { UpcomingCard } from "./UpcomingCard";

describe("an account's entries", () => {
  it("stand under their days, newest first, whatever order they came in", async () => {
    renderInApp(
      <RegisterList
        rows={[
          entry("a", { date: "2026-11-12" }),
          entry("b", { date: "2026-11-13", sub: "" }),
          entry("c", { date: "2026-11-10" }),
        ]}
        onOpen={vi.fn()}
      />,
    );
    const days = await screen.findAllByRole("heading", { level: 3 });
    expect(days.map((d) => d.textContent)).toEqual(["Today", "Yesterday", expect.stringContaining("10 Nov")]);
  });

  it("a row opens its entry; its pill the entry it is related to, by a tap or a key", async () => {
    const onOpen = vi.fn();
    const related = { id: "first", date: "2026-11-02", amount: "597.00" };
    renderInApp(<RegisterList rows={[entry("refund", { title: "Refund", related, inflow: true })]} onOpen={onOpen} />);
    await userEvent.click(await screen.findByText("Refund"));
    expect(onOpen).toHaveBeenLastCalledWith("refund");
    const pill = screen.getByRole("link", { name: "Related to an entry of 2 Nov" });
    await userEvent.click(pill);
    expect(onOpen).toHaveBeenLastCalledWith("first");
    onOpen.mockClear();
    pill.focus();
    await userEvent.keyboard("x");
    expect(onOpen).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter} ");
    expect(onOpen.mock.calls).toEqual([["first"], ["first"]]);
  });
});

describe("the entries dated ahead", () => {
  it("open their details, money in green and a transfer quiet", async () => {
    const onOpen = vi.fn();
    const item = { date: "2026-12-05", icon: "tag", line: [], amount: "100.00", income: false };
    renderInApp(
      <UpcomingCard
        open
        total={null}
        onOpen={onOpen}
        items={[
          { ...item, id: "pay", title: "Salary", kind: "income", income: true },
          { ...item, id: "sip", title: "SIP", kind: "transfer" },
          { ...item, id: "rent", title: "Rent", kind: "expense" },
        ]}
      />,
    );
    const tone = (title: string) => screen.getByText(title).closest("button")?.lastElementChild?.className ?? "";
    await screen.findByText("3 upcoming");
    expect(tone("Salary")).toMatch(/income/);
    expect(tone("SIP")).toMatch(/quiet/);
    expect(tone("Rent")).toBe("");
    await userEvent.click(screen.getByText("Rent"));
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("rent");
  });
});
