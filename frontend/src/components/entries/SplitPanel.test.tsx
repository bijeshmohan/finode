import { useQuery } from "@tanstack/react-query";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { VIEWS } from "../../api/views";
import { renderInApp, SIGNED_IN } from "../../test/render";
import { SplitPanel } from "./SplitPanel";

const ID = "7a1f6b1e-0000-4000-8000-000000000001";
const MADE = "7a1f6b1e-0000-4000-8000-000000000002";

/** Another page of the books under the sheet, which takes longer to read again than the envelopes do. */
let reads = 0;
async function read() {
  reads += 1;
  if (reads > 1) await new Promise((done) => setTimeout(done, 150));
  return "read";
}
function SlowPage() {
  useQuery({ queryKey: [...VIEWS, "slow"], queryFn: read });
  return null;
}

describe("SplitPanel", () => {
  it("the first envelope is chosen for the whole entry, though the envelopes are read before the other pages", async () => {
    let made = false;
    renderInApp(
      <>
        <SlowPage />
        <SplitPanel
          what="envelopes"
          transactionId={ID}
          categories={{
            transaction_id: ID,
            kind: "expense",
            total: "3000.00",
            split: "0.00",
            left: "3000.00",
            parts: [],
            editable: true,
          }}
          envelopes={{
            transaction_id: ID,
            direction: "out",
            flow: "3000.00",
            split: "0.00",
            left: "3000.00",
            parts: [],
            dues: "0.00",
          }}
          onDone={vi.fn()}
        />
      </>,
      {
        ...SIGNED_IN,
        "/api/views/envelopes": () => [
          200,
          { short: [], rows: made ? [{ envelope_id: MADE, name: "Groceries", balance: "0.00" }] : [] },
        ],
        "/api/envelopes/": () => {
          made = true;
          return [201, { id: MADE, name: "Groceries" }];
        },
      },
    );
    expect(await screen.findByRole("heading", { name: "No envelopes yet" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New envelope" }));
    await userEvent.type(screen.getByLabelText("Name"), "Groceries");
    await userEvent.click(screen.getByRole("button", { name: "Add envelope" }));
    expect(await screen.findByLabelText("Amount for Groceries")).toBeInTheDocument();
    expect(screen.getByText(/^All .*3,000 is in envelopes$/)).toBeInTheDocument();
  });
});
