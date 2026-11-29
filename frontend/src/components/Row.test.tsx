import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { Row } from "./Row";

describe("Row", () => {
  it("shows money in green with a plus", () => {
    render(<Row title="Salary" figure="50,000.00" figureTone="in" />);
    const figure = screen.getByText("+50,000.00");
    expect(figure.className).toMatch(/in/);
  });

  it("shows a real negative in red and ordinary amounts plain", () => {
    render(
      <>
        <Row title="Card" figure="−1,200.00" figureTone="out" />
        <Row title="Groceries" figure="300.00" />
      </>,
    );
    expect(screen.getByText("−1,200.00").className).toMatch(/out/);
    expect(screen.getByText("300.00").className).not.toMatch(/in|out/);
  });

  it("leads with its icon in a rounded tile, and draws no tile without one", () => {
    const { container } = render(
      <>
        <Row title="Swiggy" icon="utensils" />
        <Row title="Opening balance" />
      </>,
    );
    const [withIcon, without] = Array.from(container.children);
    const tile = withIcon?.firstElementChild;
    expect(tile?.className).toMatch(/tile/);
    expect(tile?.querySelector("svg")).toHaveAttribute("data-icon", "utensils");
    expect(without?.querySelector("svg")).toBeNull();
  });

  it("is a link when it leads somewhere", () => {
    render(
      <MemoryRouter>
        <Row title="HDFC" detail="Bank" to="/accounts/1" />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: /HDFC/ })).toHaveAttribute("href", "/accounts/1");
  });

  it("is a button when it opens something", () => {
    const open = vi.fn();
    render(<Row title="Coffee" onClick={open} />);
    screen.getByRole("button", { name: /Coffee/ }).click();
    expect(open).toHaveBeenCalledOnce();
  });

  it("leads with an icon when it has one, before the name", () => {
    const { container } = render(<Row title="Gifts" icon="gift" figure="10.00" />);
    const svgs = container.querySelectorAll("svg");
    expect(svgs).toHaveLength(1);
    const name = screen.getByText("Gifts");
    expect(svgs[0]?.compareDocumentPosition(name)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("has no icon when it is not given one", () => {
    const { container } = render(<Row title="HDFC" figure="10.00" />);
    expect(container.querySelector("svg")).toBeNull();
  });

  it("leaves the + to a figure that draws its own", () => {
    render(<Row title="Refund" figure={<span>+4.00</span>} figureTone="in" signInFigure />);
    expect(screen.getByText("+4.00").parentElement).toHaveTextContent(/^\+4\.00$/);
  });
});
