import { screen } from "@testing-library/react";

import { HomePage } from "./HomePage";
import { renderWithProviders } from "../test/renderWithProviders";

describe("HomePage", () => {
  it("shows the redesigned landing smoke signals", () => {
    renderWithProviders(<HomePage />);

    expect(screen.getByRole("heading", { name: /dub your videos into another language/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/target language/i)).toBeInTheDocument();
    expect(screen.getByText(/automation/i)).toBeInTheDocument();
    expect(screen.getByText(/studio control/i)).toBeInTheDocument();
  });
});
