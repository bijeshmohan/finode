import { act, render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";

import { useOpenEntry } from "./useOpenEntry";

function open(initialEntries: string[]) {
  let hook: ReturnType<typeof useOpenEntry> | undefined;
  function Page() {
    hook = useOpenEntry();
    return null;
  }
  const router = createMemoryRouter([{ path: "/transactions", element: <Page /> }], { initialEntries });
  render(<RouterProvider router={router} />);
  const now = () => {
    if (!hook) throw new Error("not drawn");
    return hook;
  };
  return {
    router,
    search: () => router.state.location.search,
    show: (id: string) => {
      act(() => {
        now()[1](id);
      });
    },
    close: () =>
      act(async () => {
        now()[2]();
        await Promise.resolve();
      }),
  };
}

describe("the entry open over a list", () => {
  it("is a step of the history: closing steps back, also after a related entry took its place", async () => {
    const page = open(["/transactions?month=2026-11"]);
    const list = page.router.state.location.key;
    page.show("a");
    expect(page.search()).toBe("?month=2026-11&open=a");
    page.show("b");
    expect(page.search()).toBe("?month=2026-11&open=b");
    await page.close();
    expect(page.router.state.location.key).toBe(list);
  });

  it.each([
    ["/transactions?month=2026-11&open=a", "?month=2026-11"],
    ["/transactions?open=a", ""],
  ])("opened by its address (%s), closing takes it off the address", async (address, left) => {
    const page = open([address]);
    page.show("b");
    await page.close();
    expect(page.search()).toBe(left);
    // Already closed: a second close stays on the page.
    await page.close();
    expect(page.router.state.location.pathname).toBe("/transactions");
  });
});
