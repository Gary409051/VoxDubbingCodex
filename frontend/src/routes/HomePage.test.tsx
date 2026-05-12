import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HomePage } from "./HomePage";
import { renderWithProviders } from "../test/renderWithProviders";

describe("HomePage", () => {
  it("keeps target language selectable by name on the landing intake", async () => {
    const user = userEvent.setup();

    renderWithProviders(<HomePage />);

    const sourceVideoInput = screen.getByLabelText(/choose source video/i);
    const targetLanguageSelect = screen.getByLabelText(/target language/i);

    await user.upload(sourceVideoInput, new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.selectOptions(targetLanguageSelect, "fr");

    expect(screen.getByRole("option", { name: "French" })).toBeInTheDocument();
    expect(targetLanguageSelect).toHaveValue("fr");
    expect(screen.getByRole("heading", { name: /choose your workflow/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /automation/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /studio control/i })).toBeInTheDocument();
  });
});
