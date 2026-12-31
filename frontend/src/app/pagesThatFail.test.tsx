import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, SIGNED_IN } from "../test/render";
import { requests } from "../test/sent";

const ID = "00000000-0000-4000-8000-000000000001";
const OTHER = "00000000-0000-4000-8000-000000000002";

/** Every page that reads something from the server, and where it reads it. */
const PAGES: [page: string, reads: string][] = [
  ["/envelopes", "/api/views/envelopes"],
  ["/envelopes/to-sort", "/api/views/to-sort"],
  [`/envelopes/${ID}`, `/api/views/envelope/${ID}`],
  [`/envelopes/${ID}/edit`, `/api/envelopes/${ID}`],
  ["/accounts", "/api/views/accounts"],
  ["/accounts/new", "/api/views/account-form"],
  [`/accounts/${ID}`, `/api/views/accounts/${ID}`],
  ["/categories", "/api/views/categories"],
  ["/categories/new", "/api/views/category-form"],
  [`/categories/${ID}`, `/api/views/categories/${ID}`],
  ["/transactions", "/api/views/transactions"],
  ["/tags", "/api/tags/"],
  ["/budget/coming-up", "/api/views/coming-up"],
  ["/contacts", "/api/views/contacts"],
  [`/contacts/${ID}`, `/api/views/contacts/${ID}`],
  [`/contacts/${ID}/edit`, `/api/contacts/${ID}`],
  [`/contacts/${ID}/opening`, "/api/views/opening-form"],
  [`/contacts/${ID}/opening/${OTHER}/edit`, "/api/views/opening-form"],
  [`/contacts/${ID}/forgive`, `/api/views/contacts/${ID}/forgive`],
  ["/profile/data", "/api/data-options"],
  ["/profile/two-step", "/api/auth/two-step"],
  ["/profile/assistants", "/api/assistants/"],
];

describe("a page whose data cannot be loaded", () => {
  it.each(PAGES)("%s says so, and asks again when told to", async (page, reads) => {
    const { fetch } = renderApp(page, { ...SIGNED_IN, [reads]: [500, { detail: "The books are being mended." }] });
    expect(await screen.findByRole("heading", { name: "Couldn’t load this" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("The books are being mended.");
    const before = requests(fetch, "GET", reads).length;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => {
      expect(requests(fetch, "GET", reads).length).toBeGreaterThan(before);
    });
  });

  it.each([
    [`/envelopes/${ID}/edit`, `/api/envelopes/${ID}`, "This envelope is gone", "/envelopes"],
    [`/accounts/${ID}`, `/api/views/accounts/${ID}`, "This account is gone", "/accounts"],
    [`/contacts/${ID}/edit`, `/api/contacts/${ID}`, "This contact is gone", "/contacts"],
    [`/categories/${ID}`, `/api/views/categories/${ID}`, "This category is gone", "/categories"],
  ])("%s about something deleted leads back to its list", async (page, reads, title, list) => {
    renderApp(page, { ...SIGNED_IN, [reads]: [404, { detail: "Not Found" }] });
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Go to / })).toHaveAttribute("href", list);
  });
});
