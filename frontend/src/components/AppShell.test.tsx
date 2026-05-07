import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { AppShell } from "./AppShell";
import { renderWithProviders } from "../test/renderWithProviders";

vi.mock("../lib/accountSession", () => ({
  clearStoredAccountKey: vi.fn(),
  getStoredAccountKey: vi.fn(() => ""),
  onStoredAccountKeyChange: vi.fn(() => () => {}),
}));

describe("AppShell", () => {
  it("keeps upload and pricing in the top navigation while legal links stay in the footer", () => {
    renderWithProviders(
      <AppShell>
        <div>Body content</div>
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: "Upload" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pricing" })).toBeInTheDocument();

    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "Terms" })).toBeInTheDocument();
  });
});
