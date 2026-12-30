import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CopyButton } from "./CopyButton";

const draw = (target?: string) =>
  render(
    <>
      <code id="secret">fn_secret</code>
      <CopyButton text="fn_secret" label="Copy" {...(target ? { target } : {})} />
    </>,
  );

const press = () =>
  act(async () => {
    fireEvent.click(screen.getByRole("button"));
    await Promise.resolve();
  });

function clipboard(writeText: () => Promise<void>) {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
}

afterEach(() => {
  Reflect.deleteProperty(navigator, "clipboard");
  window.getSelection()?.removeAllRanges();
  vi.useRealTimers();
});

describe("a copy button", () => {
  it("copies and says so for a moment", async () => {
    vi.useFakeTimers();
    const write = vi.fn(() => Promise.resolve());
    clipboard(write);
    draw("secret");
    await press();
    expect(write).toHaveBeenCalledWith("fn_secret");
    expect(screen.getByRole("button")).toHaveTextContent("Copied");
    act(() => {
      vi.advanceTimersByTime(1500);
    });
    expect(screen.getByRole("button")).toHaveTextContent("Copy");
  });

  it("selects the text where the browser refuses the clipboard, or has none", async () => {
    clipboard(() => Promise.reject(new Error("no")));
    draw("secret");
    await press();
    expect(window.getSelection()?.toString()).toBe("fn_secret");
    window.getSelection()?.removeAllRanges();
    Reflect.deleteProperty(navigator, "clipboard");
    await press();
    expect(window.getSelection()?.toString()).toBe("fn_secret");
    expect(screen.getByRole("button")).toHaveTextContent("Copy");
  });

  it("with nothing to select does nothing", async () => {
    draw();
    await press();
    expect(window.getSelection()?.toString()).toBe("");
  });
});
