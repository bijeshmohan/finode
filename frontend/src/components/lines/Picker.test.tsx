import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../../test/render";
import { groups, ids } from "./fixtures";
import { Picker } from "./Picker";

function picker(props: Partial<Parameters<typeof Picker>[0]> = {}) {
  const onChange = vi.fn();
  renderInApp(
    <Picker
      open
      title="Paid from"
      groups={groups.slice(0, 2)}
      value={null}
      onChange={onChange}
      onClose={vi.fn()}
      {...props}
    />,
  );
  return onChange;
}

describe("Picker", () => {
  it("lists the accounts under their type with their balance", async () => {
    picker();
    const sheet = await screen.findByRole("dialog", { name: "Paid from" });
    expect(within(sheet).getByRole("heading", { name: "Cash" })).toBeInTheDocument();
    expect(within(sheet).getByRole("button", { name: /Bank/ })).toHaveTextContent("5,000");
  });

  it("search narrows the list and names the group under each", async () => {
    picker();
    await userEvent.type(await screen.findByLabelText("Search"), "vis");
    expect(screen.queryByRole("button", { name: /Bank/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Visa/ })).toHaveTextContent("Credit");
  });

  it("a search with no match says so, unless a new one can be made of it", async () => {
    picker();
    await userEvent.type(await screen.findByLabelText("Search"), "petrl");
    expect(screen.getByText("No match for “petrl”.")).toBeInTheDocument();
  });

  it("a search with no match offers to make it", async () => {
    picker({ onNew: { noun: "account", open: vi.fn() } });
    await userEvent.type(await screen.findByLabelText("Search"), "petrl");
    expect(screen.getByRole("button", { name: "＋ New account “petrl”" })).toBeInTheDocument();
    expect(screen.queryByText(/No match/)).not.toBeInTheDocument();
  });

  it("chooses and greys the other side's choice", async () => {
    const onChange = picker({ otherSide: ids.card });
    expect(await screen.findByRole("button", { name: /Visa/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Bank/ }));
    expect(onChange).toHaveBeenCalledWith(ids.bank);
  });

  it("marks the chosen one", async () => {
    picker({ value: ids.bank });
    expect(await screen.findByRole("button", { name: /Bank/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("can be cleared when it allows none", async () => {
    const onChange = picker({ clearable: "No category" });
    await userEvent.click(await screen.findByRole("button", { name: "No category" }));
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("shows a category's icon and none for an account", async () => {
    picker({ groups });
    const sheet = await screen.findByRole("dialog", { name: "Paid from" });
    expect(within(sheet).getByRole("button", { name: /Food/ }).querySelector("svg")).not.toBeNull();
    expect(within(sheet).getByRole("button", { name: /Bank/ }).querySelector("svg")).toBeNull();
  });
});

describe("choosing several", () => {
  it("one ticked is an ordinary choice, and nothing ticked is still said when it began with several", async () => {
    const onMany = vi.fn();
    const onChange = picker({ onMany });
    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    await userEvent.click(screen.getByRole("button", { name: /Bank/ }));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith(ids.bank);
    expect(onMany).not.toHaveBeenCalled();
  });

  it("starts with the choice already made ticked, but not one that is the other side's", async () => {
    const onMany = vi.fn();
    picker({ onMany, value: ids.bank });
    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    expect(screen.getByRole("dialog", { name: "1 selected" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Visa/ }));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onMany).toHaveBeenCalledExactlyOnceWith([ids.bank, ids.card]);
    cleanup();
    picker({ onMany, value: ids.bank, otherSide: ids.bank });
    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    expect(screen.getByRole("dialog", { name: "0 selected" })).toBeInTheDocument();
  });
});
