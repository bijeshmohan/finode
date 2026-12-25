import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { EmptyAction, EmptyState } from "./EmptyState";
import { LoadError } from "./LoadError";
import { Skeleton } from "./Skeleton";

afterEach(() => {
  vi.restoreAllMocks();
});

function connection(online: boolean) {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(online);
  window.dispatchEvent(new Event(online ? "online" : "offline"));
}

describe("EmptyState", () => {
  it("says what is missing and offers the next step", () => {
    const add = vi.fn();
    render(
      <EmptyState icon="tag" title="Nothing recorded yet" action={<EmptyAction onClick={add}>Add one</EmptyAction>}>
        It starts here.
      </EmptyState>,
    );
    expect(screen.getByRole("heading", { name: "Nothing recorded yet" })).toBeInTheDocument();
    expect(screen.getByText("It starts here.")).toBeInTheDocument();
    screen.getByRole("button", { name: "Add one" }).click();
    expect(add).toHaveBeenCalledOnce();
  });
});

describe("a page that cannot be shown", () => {
  const gone = { what: "account", to: "/accounts", list: "Accounts" };
  const show = (error: unknown) =>
    render(
      <MemoryRouter>
        <LoadError error={error} onRetry={vi.fn()} gone={gone} />
      </MemoryRouter>,
    );

  it("offers to try again when that can work", () => {
    show(new ApiError(500, null));
    expect(screen.getByRole("heading", { name: "Couldn’t load this" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("offers the list when the thing is gone", () => {
    show(new ApiError(404, "account not found"));
    expect(screen.getByRole("heading", { name: "This account is gone" })).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("says there is no connection instead of staying grey, and goes back to waiting once there is", () => {
    connection(false);
    render(<Skeleton />);
    expect(screen.getByRole("heading", { name: "You’re offline" })).toBeInTheDocument();
    act(() => {
      connection(true);
    });
    expect(screen.queryByText("You’re offline")).not.toBeInTheDocument();
    expect(screen.getByText("Loading")).toBeInTheDocument();
  });

  it("says so for a load that failed without a connection too", () => {
    connection(false);
    show(new TypeError("Failed to fetch"));
    expect(screen.getByRole("heading", { name: "You’re offline" })).toBeInTheDocument();
  });
});
