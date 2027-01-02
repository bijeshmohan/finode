import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { envelopeIds, ids, view } from "./fixtures";

describe("the Add and Edit addresses", () => {
  it("passes how the entry starts to the form's view", async () => {
    const asked: string[] = [];
    renderApp(`/transactions/new?repeat=r1&back=%2Fenvelopes`, {
      ...SIGNED_IN,
      "/api/views/entry-form": (url) => {
        asked.push(url.search);
        return [200, view({ payee: "Swiggy" })];
      },
    });
    expect(await screen.findByRole("button", { name: "Payee: Swiggy" })).toBeInTheDocument();
    expect(asked[0]).toBe("?repeat=r1");
    expect(screen.getByRole("link", { name: "Close" })).toHaveAttribute("href", "/envelopes");
  });

  it("from an envelope's page or a tag's, the form has it filled in", async () => {
    const asked: string[] = [];
    renderApp(`/transactions/new?envelope=${envelopeIds.eating}&tag=goa-trip`, {
      ...SIGNED_IN,
      "/api/views/entry-form": (url) => {
        asked.push(url.search);
        return [200, view({ tags: ["goa-trip"], envelope_rows: [{ envelope_id: envelopeIds.eating, amount: null }] })];
      },
    });
    expect(await screen.findByRole("button", { name: "Tags: goa-trip" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Envelope/ })).toHaveTextContent("Eating");
    expect(asked[0]).toBe(`?envelope=${envelopeIds.eating}&tag=goa-trip`);
  });

  it("?mode=split&with= asks for a Split with the contact", async () => {
    const asked: string[] = [];
    renderApp(`/transactions/new?mode=split&with=${ids.ada}`, {
      ...SIGNED_IN,
      "/api/views/entry-form": (url) => {
        asked.push(url.search);
        return [
          200,
          view({
            mode: "split",
            contacts: [{ id: ids.ada, name: "Ada" }],
            expense_share: {
              kind: "expense",
              method: "equal",
              self_value: null,
              contacts: [{ contact_id: ids.ada, value: null }],
            },
          }),
        ];
      },
    });
    expect(await screen.findByRole("button", { name: /^Split with Ada/ })).toBeInTheDocument();
    expect(asked[0]).toBe(`?with=${ids.ada}&mode=split`);
  });

  it("a shared bill opens in Split", async () => {
    renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": [200, view({ editing: true, mode: "split", contacts: [{ id: ids.ada, name: "Ada" }] })],
    });
    expect(await screen.findByRole("button", { name: /^Split/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
  });

  it("an entry with several lines opens with them", async () => {
    const line = (choice: string, amount: string) => ({ choice, amount, category_id: null, posted_on: null });
    renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": [
        200,
        view({
          editing: true,
          total: "100.00",
          from_rows: [line(ids.bank, "100.00")],
          to_rows: [line(ids.food, "60.00"), line(ids.emi, "40.00")],
        }),
      ],
    });
    expect(await screen.findAllByRole("button", { name: /^Category/ })).toHaveLength(2);
  });

  it("edits the entry in the address", async () => {
    const asked: string[] = [];
    renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": (url) => {
        asked.push(url.search);
        return [200, view({ editing: true })];
      },
    });
    expect(await screen.findByRole("button", { name: "Save changes" })).toBeInTheDocument();
    expect(asked[0]).toBe("?transaction_id=t9");
  });

  it("an entry a contact's page looks after opens that page", async () => {
    const { router } = renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": [200, view({ editing: true, contact_page: ids.ada })],
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/contacts/${ids.ada}`);
    });
  });

  it("an entry that cannot be found says so", async () => {
    renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": [404, { detail: "transaction not found" }],
    });
    expect(await screen.findByRole("heading", { name: "This transaction is gone" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Transactions" })).toHaveAttribute("href", "/transactions");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("deleting from the Edit screen goes back, not to an entry that cannot be found", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let deleted = false;
    const { router } = renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": () =>
        deleted ? [404, { detail: "transaction not found" }] : [200, view({ editing: true })],
      "/api/transactions/t9": () => {
        deleted = true;
        return [200, {}];
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Delete transaction" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/transactions");
    });
  });

  it("goes back after deleting even when another view is slow to refresh", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let deleted = false;
    const { router } = renderApp(`/transactions/t9/edit`, {
      ...SIGNED_IN,
      "/api/views/entry-form": () =>
        deleted ? [404, { detail: "transaction not found" }] : [200, view({ editing: true })],
      "/api/views/todo": () =>
        new Promise((done) => {
          setTimeout(() => {
            done([200, { count: 0 }]);
          }, 150);
        }),
      "/api/transactions/t9": () => {
        deleted = true;
        return [200, {}];
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Delete transaction" }));
    await waitFor(
      () => {
        expect(router.state.location.pathname).toBe("/transactions");
      },
      { timeout: 2000 },
    );
  });
});

describe("a form that did not come", () => {
  it("is asked for again", async () => {
    const answers: Answers = { ...SIGNED_IN, "/api/views/entry-form": [500, {}] };
    renderApp("/transactions/new", answers);
    const again = await screen.findByRole("button", { name: "Try again" });
    answers["/api/views/entry-form"] = [200, view()];
    await userEvent.click(again);
    expect(await screen.findByLabelText("Amount")).toBeInTheDocument();
  });
});
