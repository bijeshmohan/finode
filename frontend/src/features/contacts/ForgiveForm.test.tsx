import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { sentTo } from "../../test/sent";
import { ids } from "./fixtures";
import type { ForgiveFormView } from "./queries";

const INR: Answers = { "/api/profile/": [200, { default_currency: "INR" }] };
const GIFTS = "00000000-0000-4000-8000-00000000f001";

function view(over: Partial<ForgiveFormView> = {}): ForgiveFormView {
  return {
    contact_name: "Alice",
    direction: "receivable",
    owed: "400.00",
    date: "2026-11-13",
    outside: false,
    categories: [
      { title: "Expenses", options: [{ id: GIFTS, label: "Gifts given", budget: false, balance: null, icon: "tag" }] },
    ],
    ...over,
  };
}

function open(form: ForgiveFormView, more: Answers = {}) {
  return renderApp(`/contacts/${ids.alice}/forgive`, {
    ...SIGNED_IN,
    ...INR,
    [`/api/views/contacts/${ids.alice}/forgive`]: [200, form],
    [`/api/views/contacts/${ids.alice}`]: "never",
    ...more,
  });
}

describe("forgiving outside the budget", () => {
  it("asks for no category and says it stays outside", async () => {
    const { fetch } = renderApp(`/contacts/${ids.alice}/forgive?outside=1`, {
      ...SIGNED_IN,
      ...INR,
      [`/api/views/contacts/${ids.alice}/forgive`]: [200, view({ outside: true, categories: [] })],
      [`/api/views/contacts/${ids.alice}`]: "never",
      [`/api/contacts/${ids.alice}/forgive`]: [201, {}],
    });
    expect(await screen.findByText(/outside the budget/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Category/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Forgive" }));
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(true);
    });
    const call = fetch.mock.calls.find(([r]) => r.method === "POST");
    if (!call) throw new Error("nothing sent");
    expect(await call[0].clone().json()).toMatchObject({ category_id: null, outside: true });
    expect(fetch.mock.calls.some(([r]) => r.url.includes("outside=true"))).toBe(true);
  });
});

describe("forgiving", () => {
  it("lets go of what they owe under a category and opens their page", async () => {
    const { fetch, router } = open(view(), { [`/api/contacts/${ids.alice}/forgive`]: [201, {}] });
    expect(await screen.findByRole("heading", { level: 1, name: "Forgive Alice" })).toBeInTheDocument();
    expect(screen.getByLabelText("Amount")).toHaveValue("400.00");
    await userEvent.click(screen.getByRole("button", { name: "Forgive" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("choose a category!");
    await userEvent.click(screen.getByRole("button", { name: "Category: Choose…" }));
    await userEvent.click(await screen.findByRole("button", { name: /Gifts given/ }));
    await userEvent.clear(screen.getByLabelText("Amount"));
    await userEvent.type(screen.getByLabelText("Amount"), "150");
    await userEvent.click(screen.getByRole("button", { name: "Forgive" }));
    await waitFor(() => {
      expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(true);
    });
    const call = fetch.mock.calls.find(([r]) => r.method === "POST");
    if (!call) throw new Error("nothing sent");
    expect(new URL(call[0].url).pathname).toBe(`/api/contacts/${ids.alice}/forgive`);
    expect(await call[0].clone().json()).toEqual({
      direction: "receivable",
      amount: "150.00",
      category_id: GIFTS,
      date: "2026-11-13",
      description: null,
      outside: false,
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/contacts/${ids.alice}`);
    });
    expect(await screen.findByText("Forgiven")).toBeInTheDocument();
  });

  it("says when they let you off", async () => {
    open(view({ direction: "payable", owed: "90.00", categories: [] }));
    expect(await screen.findByRole("heading", { level: 1, name: "Alice let you off" })).toBeInTheDocument();
    expect(screen.getByText(/You owe Alice .*90\. What they let you off counts as earning/)).toBeInTheDocument();
  });

  it("has nothing to do when nothing is owed", async () => {
    open(view({ direction: null, owed: "0.00" }));
    expect(
      await screen.findByText("Nothing is owed between you and Alice: there is nothing to forgive."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Forgive" })).not.toBeInTheDocument();
  });
});

describe("the forgive form", () => {
  it("wants an amount", async () => {
    const { fetch } = open(view());
    await userEvent.clear(await screen.findByLabelText("Amount"));
    await userEvent.click(screen.getByRole("button", { name: "Forgive" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("enter the amount!");
    expect(fetch.mock.calls.some(([r]) => r.method === "POST")).toBe(false);
  });

  it("sends its day and note, and says a refusal", async () => {
    const FORGIVE = `/api/contacts/${ids.alice}/forgive`;
    const { fetch } = open(view({ outside: true, direction: "payable", owed: "90.00" }), {
      [FORGIVE]: [400, { detail: "that is more than is owed!" }],
    });
    expect(await screen.findByText(/You owe Alice .*90 outside the budget/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-11-10" } });
    await userEvent.type(screen.getByLabelText("Note (optional)"), "Birthday");
    await userEvent.click(screen.getByRole("button", { name: "Record" }));
    expect(await sentTo(fetch, "POST", FORGIVE)).toMatchObject({ date: "2026-11-10", description: "Birthday" });
    expect(await screen.findByRole("alert")).toHaveTextContent("that is more than is owed!");
  });

  it("being let off is said when it is done", async () => {
    open(view({ outside: true, direction: "payable", owed: "90.00" }), {
      [`/api/contacts/${ids.alice}/forgive`]: [201, {}],
    });
    await userEvent.click(await screen.findByRole("button", { name: "Record" }));
    expect(await screen.findByText("Let off")).toBeInTheDocument();
  });
});
