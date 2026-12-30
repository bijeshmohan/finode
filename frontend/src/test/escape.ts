// Pressing Escape on a sheet, for the tests.
import { act, fireEvent, screen } from "@testing-library/react";

/** Escape on the sheet on top, as a browser sends it to a modal dialog (jsdom does not; the browser tests press the
 * real key). */
export async function pressEscape(): Promise<void> {
  const top = screen.getAllByRole("dialog").at(-1);
  if (!top) throw new Error("no sheet is open");
  await act(async () => {
    fireEvent(top, new Event("cancel", { cancelable: true }));
    await Promise.resolve();
  });
}
