import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Sheet } from "./Sheet";

describe("Sheet", () => {
  it("a press on an inner sheet's Save saves that sheet's form once, not the outer one's", () => {
    const outer = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    const inner = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    render(
      <Sheet open onClose={vi.fn()} title="New category">
        <form onSubmit={outer}>
          <button type="submit">Create</button>
        </form>
        <Sheet open onClose={vi.fn()} title="Icon">
          <form onSubmit={inner}>
            <p>Icons</p>
            <button type="submit">Use</button>
          </form>
        </Sheet>
      </Sheet>,
    );
    fireEvent.pointerDown(screen.getByRole("button", { name: "Use" }));
    fireEvent.click(screen.getByText("Icons"));
    expect(inner).toHaveBeenCalledOnce();
    expect(outer).not.toHaveBeenCalled();
  });

  it("a press that starts on Save saves, even when the sheet moves before it ends", () => {
    const onSubmit = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Groceries">
        <form onSubmit={onSubmit}>
          <p>Spent</p>
          <button type="submit">Save</button>
        </form>
      </Sheet>,
    );
    // The keyboard closing moved the sheet: the finger lifts over another part of it, so the click lands there.
    fireEvent.pointerDown(screen.getByRole("button", { name: "Save" }));
    fireEvent.click(screen.getByText("Spent"));
    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onClose).not.toHaveBeenCalled();
    // Or past the sheet, onto the page: still Save.
    fireEvent.pointerDown(screen.getByRole("button", { name: "Save" }));
    fireEvent.click(document.body);
    expect(onSubmit).toHaveBeenCalledTimes(2);
    expect(onClose).not.toHaveBeenCalled();
    // A press that started elsewhere is an ordinary click.
    fireEvent.pointerDown(screen.getByText("Spent"));
    fireEvent.click(screen.getByText("Spent"));
    expect(onSubmit).toHaveBeenCalledTimes(2);
  });

  it("opens with its title and content", () => {
    render(
      <Sheet open onClose={vi.fn()} title="Coffee">
        details
      </Sheet>,
    );
    expect(screen.getByRole("dialog", { name: "Coffee" })).toHaveAttribute("open");
    expect(screen.getByText("details")).toBeInTheDocument();
  });

  it("Escape closes it", () => {
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Coffee">
        details
      </Sheet>,
    );
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("a sheet opened from inside another closes on its own", () => {
    const outer = vi.fn();
    const inner = vi.fn();
    render(
      <Sheet open onClose={outer} title="New category">
        <Sheet open onClose={inner} title="Icon">
          icons
        </Sheet>
      </Sheet>,
    );
    const icon = screen.getByRole("dialog", { name: "Icon" });
    fireEvent(icon, new Event("cancel", { cancelable: true }));
    fireEvent(icon, new Event("close"));
    expect(inner).toHaveBeenCalled();
    expect(outer).not.toHaveBeenCalled();
  });

  it("a tap on the dimmed area closes it, a tap inside does not", () => {
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Coffee">
        details
      </Sheet>,
    );
    fireEvent.click(screen.getByText("details"));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("closing calls the dialog's own close(), so the browser gives focus back to the opener", () => {
    const close = vi.spyOn(HTMLDialogElement.prototype, "close");
    const { rerender } = render(
      <Sheet open onClose={vi.fn()} title="Coffee">
        details
      </Sheet>,
    );
    rerender(
      <Sheet open={false} onClose={vi.fn()} title="Coffee">
        details
      </Sheet>,
    );
    expect(close).toHaveBeenCalledOnce();
    expect(screen.getByRole("dialog", { hidden: true })).not.toHaveAttribute("open");
    close.mockRestore();
  });

  it("a dialog the browser closed by itself tells the page", () => {
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Coffee">
        details
      </Sheet>,
    );
    screen.getByRole<HTMLDialogElement>("dialog").close();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("is marked as typing while a field in it has focus", () => {
    render(
      <Sheet open onClose={vi.fn()} title="Coffee">
        <input aria-label="Amount" />
      </Sheet>,
    );
    const dialog = screen.getByRole("dialog");
    fireEvent.focusIn(screen.getByLabelText("Amount"));
    expect(dialog).toHaveAttribute("data-typing");
  });

  it("a press that began inside never closes it, even when the release lands on the dimmed area", () => {
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Coffee">
        details
      </Sheet>,
    );
    fireEvent.pointerDown(screen.getByText("details"));
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("a tap on the dimmed area while typing only puts the keyboard away", () => {
    const onClose = vi.fn();
    render(
      <Sheet open onClose={onClose} title="Coffee">
        <input aria-label="Amount" />
      </Sheet>,
    );
    const field = screen.getByLabelText("Amount");
    field.focus();
    fireEvent.pointerDown(screen.getByRole("dialog"));
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).not.toHaveBeenCalled();
    expect(field).not.toHaveFocus();
    fireEvent.pointerDown(screen.getByRole("dialog"));
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).toHaveBeenCalledOnce();
  });
});
