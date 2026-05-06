import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { HomePage } from "./HomePage";
import { renderWithProviders } from "../test/renderWithProviders";

describe("HomePage", () => {
  it("reveals workflow choices after source video and target language are provided", async () => {
    const user = userEvent.setup();

    renderWithProviders(<HomePage />);

    const sourceVideoInput = screen.getByLabelText(/choose source video/i);
    const targetLanguageInput = screen.getByLabelText(/target language/i);

    await user.upload(sourceVideoInput, new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.clear(targetLanguageInput);
    await user.type(targetLanguageInput, "fr");

    expect(screen.getByRole("heading", { name: /choose your workflow/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /automation/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /studio control/i })).toBeInTheDocument();
  });
});
