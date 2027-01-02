import { fireEvent, render, screen } from "@testing-library/react";
import type { Card } from "../../api/client";
import { CardModal } from "./CardModal";

const card: Card = {
  id: "en:base1-4",
  language: "en",
  set_id: "base1",
  name: "Sunspire Stag",
  number: "4",
  image_path: null,
  image_hires_url: null,
};

describe("CardModal", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal() {
      this.setAttribute("open", "");
    };
    HTMLDialogElement.prototype.close = function close() {
      this.removeAttribute("open");
    };
  });

  it("saves quantity, variant, condition, and notes for an entry", () => {
    const onStatusChange = vi.fn();
    render(
      <CardModal
        card={card}
        status="have"
        entry={{ quantity: 2, variant: "holo", condition: "mint", notes: "Binder 1" }}
        onStatusChange={onStatusChange}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Quantity")).toHaveValue(2);
    expect(screen.getByLabelText("Variant")).toHaveValue("holo");
    expect(screen.getByLabelText("Condition")).toHaveValue("mint");
    expect(screen.getByLabelText("Notes")).toHaveValue("Binder 1");

    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Notes"), { target: { value: "For trade" } });
    fireEvent.click(screen.getByRole("button", { name: "Save details" }));

    expect(onStatusChange).toHaveBeenCalledWith("have", {
      quantity: 4,
      variant: "holo",
      condition: "mint",
      notes: "For trade",
    });
  });
});
