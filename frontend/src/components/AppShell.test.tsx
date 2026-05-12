import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "./AppShell";
import { renderWithProviders } from "../test/renderWithProviders";

vi.mock("../lib/accountSession", () => ({
  clearStoredAccountKey: vi.fn(),
  getStoredAccountKey: vi.fn(() => ""),
  onStoredAccountKeyChange: vi.fn(() => () => {}),
}));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AppShell", () => {
  it("keeps home and pricing in the top navigation while legal links stay in the footer", () => {
    renderWithProviders(
      <AppShell>
        <div>Body content</div>
      </AppShell>,
      { initialEntries: ["/jobs/job-1?access_token=token&tab=preview"] },
    );

    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Home" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Pricing" })).toHaveAttribute(
      "href",
      "/pricing?returnTo=%2Fjobs%2Fjob-1%3Faccess_token%3Dtoken%26tab%3Dpreview",
    );
    expect(within(nav).queryByRole("link", { name: "Terms" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/signin?returnTo=%2Fjobs%2Fjob-1%3Faccess_token%3Dtoken%26tab%3Dpreview",
    );

    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "Terms" })).toBeInTheDocument();
    expect(within(footer).getByRole("link", { name: "Privacy" })).toBeInTheDocument();
  });

  it("publishes the measured topbar height as a shell CSS variable", async () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      if (this.classList.contains("topbar")) {
        return {
          width: 0,
          height: 96,
          top: 0,
          left: 0,
          right: 0,
          bottom: 96,
          x: 0,
          y: 0,
          toJSON() {
            return {};
          },
        } as DOMRect;
      }

      return {
        width: 0,
        height: 0,
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        x: 0,
        y: 0,
        toJSON() {
          return {};
        },
      } as DOMRect;
    });

    renderWithProviders(
      <AppShell>
        <div>Body content</div>
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByText("Body content").closest(".app-shell")).toHaveStyle("--shell-topbar-height: 96px");
    });
  });
});
