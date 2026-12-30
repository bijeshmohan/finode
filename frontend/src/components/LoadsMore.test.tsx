import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { scrolling } from "../test/scroll";
import { LoadsMore } from "./LoadsMore";

function list(overrides = {}) {
  return {
    hasNextPage: true,
    isFetching: false,
    isFetchNextPageError: false,
    fetchNextPage: vi.fn(() => Promise.resolve()),
    ...overrides,
  };
}

describe("the end of a list with more to come", () => {
  it("asks for the next part when it nears the screen, once, and not before", () => {
    const scroll = scrolling();
    const paged = list();
    render(<LoadsMore list={paged} />);
    expect(paged.fetchNextPage).not.toHaveBeenCalled();
    scroll.reachEnd();
    scroll.reachEnd();
    expect(paged.fetchNextPage).toHaveBeenCalledTimes(1);
  });

  it("goes on after each part, for a list still short of the screen", () => {
    const scroll = scrolling();
    const paged = list();
    const { rerender } = render(<LoadsMore list={paged} />);
    scroll.reachEnd();
    rerender(<LoadsMore list={{ ...paged, isFetching: true }} />);
    expect(scroll.watching()).toBe(false);
    rerender(<LoadsMore list={paged} />);
    scroll.reachEnd();
    expect(paged.fetchNextPage).toHaveBeenCalledTimes(2);
  });

  it("waits while the list is read again, so a deleted entry does not stay on it", () => {
    const scroll = scrolling();
    const paged = list({ isFetching: true });
    render(<LoadsMore list={paged} />);
    scroll.reachEnd();
    expect(paged.fetchNextPage).not.toHaveBeenCalled();
  });

  it("a part that did not come is asked for again only by hand", async () => {
    const scroll = scrolling();
    const paged = list({ isFetchNextPageError: true });
    render(<LoadsMore list={paged} />);
    scroll.reachEnd();
    expect(paged.fetchNextPage).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(paged.fetchNextPage).toHaveBeenCalledTimes(1);
  });

  it("draws nothing at the end of the whole list", () => {
    const { container } = render(<LoadsMore list={list({ hasNextPage: false })} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("the end of a list still off the screen", () => {
  it("asks for nothing when the browser says it is not in view", () => {
    let say: (entries: { isIntersecting: boolean }[]) => void = () => undefined;
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: typeof say) {
          say = callback;
        }
        observe() {
          say([{ isIntersecting: false }]);
        }
        disconnect() {
          /* nothing to stop */
        }
      },
    );
    const paged = list();
    render(<LoadsMore list={paged} />);
    expect(paged.fetchNextPage).not.toHaveBeenCalled();
  });
});
