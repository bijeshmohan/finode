// The pages the tab bar and the sidebar reach directly: moving between two of them is a fade, like a tab bar's.
const TOP_PAGES = new Set([
  "/envelopes",
  "/accounts",
  "/categories",
  "/tags",
  "/transactions",
  "/contacts",
  "/settings",
]);

export type Motion = "fade" | "forward" | "back";

/** How a screen arrives (2026-12-13): a page opened from another slides in from the right as on a phone, Back brings
 *  the earlier one in from the left, and the pages of the tab bar fade into each other. */
export function screenMotion(from: string, to: string, back: boolean): Motion {
  if (TOP_PAGES.has(from) && TOP_PAGES.has(to)) return "fade";
  return back ? "back" : "forward";
}
