import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import { type Answers, renderInApp, SIGNED_IN } from "../../test/render";
import { type Choice, Split } from "./Split";

const INR: Answers = { ...SIGNED_IN, "/api/profile/": [200, { default_currency: "INR" }] };
const FOOD: Choice = { id: "food", name: "Food", icon: "utensils", tint: "rose" };
const RENT: Choice = { id: "rent", name: "Rent", icon: "house" };
const GROCERIES: Choice = { id: "groceries", name: "Groceries", sub: "₹900 in it" };

function show(over: Partial<React.ComponentProps<typeof Split>> = {}) {
  const onSave = vi.fn();
  const onBack = vi.fn();
  renderInApp(
    <Split
      what="categories"
      total="1000.00"
      totalNote="in all"
      parts={[]}
      choices={[FOOD, RENT]}
      saving={false}
      error={null}
      onSave={onSave}
      onBack={onBack}
      {...over}
    />,
    INR,
  );
  return { onSave, onBack };
}
/** The line under the rows; the ₹ comes once the profile has. */
const says = (words: string) =>
  waitFor(() => {
    expect(screen.getByText(/category|envelopes|more than|not in an/, { selector: "[role=status]" })).toHaveTextContent(
      words,
    );
  });
async function amount(name: string, value: string) {
  const field = screen.getByLabelText(`Amount for ${name}`);
  await userEvent.clear(field);
  if (value) await userEvent.type(field, value);
}

describe("splitting an entry's categories", () => {
  it("the first takes all of it, the next what is left, and Save sends the rows with an amount", async () => {
    const { onSave } = show();
    await screen.findByRole("heading", { name: "Categories" });
    await userEvent.click(screen.getByRole("button", { name: "Food" }));
    expect(screen.getByLabelText("Amount for Food")).toHaveValue("1000.00");
    await says("All ₹1,000 has a category");
    await amount("Food", "600");
    await says("₹400 with no category yet");
    const more = screen.getByRole("button", { name: "Add a category" });
    await userEvent.click(more);
    await userEvent.click(within(screen.getByRole("group", { name: "Choose a category" })).getByRole("button"));
    expect(screen.getByLabelText("Amount for Rent")).toHaveValue("400.00");
    await amount("Rent", "");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSave).toHaveBeenCalledExactlyOnceWith([{ id: "food", amount: "600.00" }]);
  });

  it("more than the entry cannot be saved, until a row is taken out", async () => {
    show({
      parts: [
        { id: "food", amount: "700" },
        { id: "rent", amount: "500" },
        { id: "gone", amount: "1" },
      ],
    });
    await screen.findByLabelText("Amount for Food");
    await says("₹200 more than the entry");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Take out Rent" }));
    await says("₹300 with no category yet");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("a row added when nothing is left starts empty", async () => {
    show({ parts: [{ id: "food", amount: "1000" }] });
    await userEvent.click(await screen.findByRole("button", { name: "Add a category" }));
    await userEvent.click(screen.getByRole("button", { name: "Rent" }));
    expect(screen.getByLabelText("Amount for Rent")).toHaveValue("");
  });

  it("says where to make one when there is none, and what the server refused", async () => {
    show({ choices: [], error: new ApiError(409, "This entry was changed elsewhere.") });
    expect(await screen.findByText("No categories yet: add one from the Categories page.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("This entry was changed elsewhere.");
  });
});

describe("splitting an entry's envelopes", () => {
  it("says what is in each, and what no envelope has", async () => {
    show({ what: "envelopes", totalNote: "left the budget", choices: [GROCERIES], parts: [] });
    await userEvent.click(await screen.findByRole("button", { name: "Groceries" }));
    expect(screen.getByText("₹900 in it")).toBeInTheDocument();
    await says("All ₹1,000 is in envelopes");
    await amount("Groceries", "100");
    await says("₹900 not in an envelope yet");
    await amount("Groceries", "1500");
    await says("₹500 more than the money that crossed");
  });

  it("goes back without saving", async () => {
    const { onBack, onSave } = show({ what: "envelopes", choices: [GROCERIES, { id: "fun", name: "Fun" }] });
    await userEvent.click(await screen.findByRole("button", { name: "Back to the entry" }));
    expect(onBack).toHaveBeenCalledOnce();
    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Add an envelope" })).toHaveAttribute("aria-expanded", "true");
  });
});
