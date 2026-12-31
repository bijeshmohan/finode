import { createEvent, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, Link, Outlet, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";

import { TrailProvider } from "../hooks/trail";
import { BackLink } from "./BackLink";

function open(initialEntries: string[]) {
  const router = createMemoryRouter(
    [
      {
        element: (
          <TrailProvider>
            <Outlet />
          </TrailProvider>
        ),
        children: [
          { path: "/tags", element: <Link to="/tags/goa">goa</Link> },
          { path: "/tags/goa", element: <BackLink to="/tags">Tags</BackLink> },
        ],
      },
    ],
    { initialEntries },
  );
  render(<RouterProvider router={router} />);
  return router;
}

describe("a page's way back", () => {
  it("steps back to the page as it was left", async () => {
    const router = open(["/tags"]);
    const first = router.state.location.key;
    await userEvent.click(screen.getByRole("link", { name: "goa" }));
    await userEvent.click(await screen.findByRole("link", { name: "Tags" }));
    await screen.findByRole("link", { name: "goa" });
    expect(router.state.location.key).toBe(first);
  });

  it("opens the page when it was not visited before", async () => {
    const router = open(["/tags/goa"]);
    await userEvent.click(screen.getByRole("link", { name: "Tags" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/tags");
    });
  });

  it.each([{ button: 1 }, { metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }])(
    "leaves a click for a new tab or a download to the browser: %o",
    (how) => {
      const router = open(["/tags/goa"]);
      const link = screen.getByRole("link", { name: "Tags" });
      const click = createEvent.click(link, how);
      fireEvent(link, click);
      expect(router.state.location.pathname).toBe("/tags/goa");
    },
  );
});
