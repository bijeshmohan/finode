import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderInApp } from "../../test/render";
import { DateChip } from "./DateChip";

describe("an entry's day", () => {
  it("is said in words over the phone's own date picker, and cannot be emptied", async () => {
    const onChange = vi.fn();
    renderInApp(
      <>
        <DateChip value="2026-11-13" onChange={onChange} />
        <DateChip value="2026-11-13" onChange={onChange} label="Posted" short />
        <DateChip value="2026-11-02" onChange={onChange} label="Earlier" short />
      </>,
    );
    const day = await screen.findByLabelText("Date");
    expect(screen.getByLabelText("Posted").closest("label")).toHaveTextContent(/^Today$/);
    expect(screen.getByLabelText("Earlier").closest("label")).toHaveTextContent("2 Nov");
    fireEvent.change(day, { target: { value: "" } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(day, { target: { value: "2026-11-01" } });
    expect(onChange).toHaveBeenCalledExactlyOnceWith("2026-11-01");
  });
});
