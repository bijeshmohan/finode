// Testing Library's DOM matchers (toBeInTheDocument, toHaveAttribute…) and a clean DOM after every test.
import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
});

// jsdom has no modal dialogs: just enough of one for the Sheet's tests (real browsers are covered by backend/tests/e2e).
if (!("showModal" in HTMLDialogElement.prototype)) {
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    },
    show(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    },
    close(this: HTMLDialogElement) {
      this.removeAttribute("open");
      this.dispatchEvent(new Event("close"));
    },
  });
}

// Nor an IntersectionObserver: a test that needs one says what is on the screen (test/scroll.ts).
if (!("IntersectionObserver" in window)) {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {
        /* nothing comes into view by itself */
      }
      disconnect() {
        /* nothing to stop */
      }
    },
  );
}
