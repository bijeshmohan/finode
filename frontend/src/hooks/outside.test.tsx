// A page's own hooks, used where the app's frame is not around them (a test, a page drawn alone): harmless, not a crash.
import { render, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useNewEntryHere, useNewEntryUrl } from "./newEntry";
import { useSession } from "./session";
import { useTabTitle } from "./title";
import { useToast } from "./toast";

describe("outside the app's frame", () => {
  it("naming the tab, a toast and the plus do nothing", () => {
    function Alone() {
      useTabTitle("HDFC");
      useNewEntryHere("/transactions/new?account=x");
      useToast()("Saved");
      return <p>{useNewEntryUrl()}</p>;
    }
    const before = document.title;
    const { container } = render(<Alone />);
    expect(container).toHaveTextContent("/transactions/new");
    expect(document.title).toBe(before);
  });

  it("asking who is signed in is a mistake in the code, and says so", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => renderHook(() => useSession())).toThrow("useSession is only for screens inside SessionProvider");
    vi.restoreAllMocks();
  });
});
