import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { type Answers, renderApp, SIGNED_IN } from "../../test/render";
import { requests, sentTo } from "../../test/sent";
import { ids } from "./fixtures";

const FOOD = `/api/envelopes/${ids.food}`;
const EDIT = `/envelopes/${ids.food}/edit`;
const food = { id: ids.food, name: "Food", details: "Groceries too" };

const open = (path: string, more: Answers = {}) => renderApp(path, { ...SIGNED_IN, ...more });

afterEach(() => {
  vi.restoreAllMocks();
});

describe("a new envelope", () => {
  it("sends its name and note, and goes back to the list", async () => {
    const { fetch, router } = open("/envelopes/new", { "/api/envelopes/": [201, food] });
    await userEvent.type(await screen.findByLabelText("Name"), " Food ");
    await userEvent.click(screen.getByText("+ Add a note"));
    await userEvent.type(screen.getByLabelText("Notes"), "Groceries too");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    expect(await sentTo(fetch, "POST", "/api/envelopes/")).toEqual({ name: "Food", details: "Groceries too" });
    expect(await screen.findByText("Envelope added")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/envelopes");
  });

  it("goes back where it was opened from", async () => {
    const { fetch, router } = open("/envelopes/new?back=/tags", { "/api/envelopes/": [201, food] });
    expect(await screen.findByRole("link", { name: "Back" })).toHaveAttribute("href", "/tags");
    await userEvent.type(screen.getByLabelText("Name"), "Food");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    expect(await sentTo(fetch, "POST", "/api/envelopes/")).toEqual({ name: "Food", details: null });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/tags");
    });
  });

  it("a refusal is said on the form", async () => {
    open("/envelopes/new", { "/api/envelopes/": [422, { detail: "you already have an envelope called Food!" }] });
    await userEvent.type(await screen.findByLabelText("Name"), "Food");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("you already have an envelope called Food!");
    expect(screen.getByLabelText("Name")).toHaveValue("Food");
  });
});

describe("editing an envelope", () => {
  const page = `${EDIT}?back=/envelopes/${ids.food}`;

  it("sends only what changed", async () => {
    const { fetch, router } = open(page, { [FOOD]: [200, food] });
    expect(await screen.findByRole("link", { name: "Food" })).toHaveAttribute("href", `/envelopes/${ids.food}`);
    await userEvent.clear(screen.getByLabelText("Name"));
    await userEvent.type(screen.getByLabelText("Name"), "Eating");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await sentTo(fetch, "PATCH", FOOD)).toEqual({ name: "Eating" });
    expect(await screen.findByText("Envelope updated")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/envelopes/${ids.food}`);
  });

  it("a note taken away is sent as none", async () => {
    const { fetch } = open(page, { [FOOD]: [200, food] });
    await userEvent.clear(await screen.findByLabelText("Notes"));
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await sentTo(fetch, "PATCH", FOOD)).toEqual({ details: null });
  });

  it("with nothing changed sends nothing and goes back", async () => {
    const { fetch, router } = open(page, { [FOOD]: [200, { ...food, details: null }] });
    await userEvent.click(await screen.findByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/envelopes/${ids.food}`);
    });
    expect(requests(fetch, "PATCH", FOOD)).toHaveLength(0);
  });

  it("deleting asks first, then goes to the list", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    const { fetch, router } = open(page, {
      [FOOD]: (_, request) => (request.method === "DELETE" ? [204, null] : [200, food]),
    });
    const button = await screen.findByRole("button", { name: /Delete/ });
    await userEvent.click(button);
    expect(ask).toHaveBeenCalledWith("Delete envelope 'Food'?");
    expect(requests(fetch, "DELETE", FOOD)).toHaveLength(0);
    await userEvent.click(button);
    expect(await screen.findByText("Envelope deleted")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/envelopes");
  });

  it("says why one can't be deleted", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    open(page, {
      [FOOD]: (_, request) => (request.method === "DELETE" ? [409, { detail: "it still holds money!" }] : [200, food]),
    });
    await userEvent.click(await screen.findByRole("button", { name: /Delete/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("it still holds money!");
  });
});
