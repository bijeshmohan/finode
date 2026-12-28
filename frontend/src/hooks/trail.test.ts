import { NavigationType } from "react-router";
import { describe, expect, it } from "vitest";

import { follow, stepsBackTo, type Trail } from "./trail";

function visit(trail: Trail, address: string, how = NavigationType.Push, key = address): Trail {
  const [pathname = "", query] = address.split("?");
  return follow(trail, { key, pathname, search: query ? `?${query}` : "" }, how);
}
const start: Trail = { steps: [], at: 0 };
const walk = (...addresses: string[]) => addresses.reduce((trail, address) => visit(trail, address), start);

describe("the way back", () => {
  it("is the last visit to the page, over a sheet and a form", () => {
    const trail = walk("/transactions?month=2026-01", "/transactions?month=2026-01&open=t1", "/transactions/t1/edit");
    expect(stepsBackTo(trail, "/transactions?month=2026-01")).toBe(-2);
  });

  it("finds a page however it was filtered, but not with a sheet open", () => {
    const trail = walk("/contacts?show=owed", "/contacts?show=owed&open=x", "/contacts/p1");
    expect(stepsBackTo(trail, "/contacts")).toBe(-2);
  });

  it("does not take one list for another", () => {
    expect(stepsBackTo(walk("/categories", "/categories/new"), "/categories?kind=expense")).toBeNull();
    expect(stepsBackTo(walk("/accounts/a", "/accounts/b"), "/accounts")).toBeNull();
  });

  it("forgets what a new visit replaced after going back", () => {
    let trail = walk("/accounts", "/accounts/a");
    trail = visit(trail, "/accounts", NavigationType.Pop);
    trail = visit(trail, "/tags");
    expect(trail.steps.map((s) => s.pathname)).toEqual(["/accounts", "/tags"]);
    trail = visit(trail, "/contacts", NavigationType.Replace);
    expect(stepsBackTo(trail, "/accounts")).toBe(-1);
  });

  it("starts again on a step from before a reload", () => {
    const trail = visit(walk("/accounts", "/accounts/a"), "/tags", NavigationType.Pop);
    expect(trail).toMatchObject({ at: 0, steps: [{ pathname: "/tags" }] });
  });
});
