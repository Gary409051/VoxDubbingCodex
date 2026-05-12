import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach } from "vitest";

import { renderWithProviders } from "../test/renderWithProviders";
import { SignInPage } from "./SignInPage";

const { navigateMock, getAccountWorkspaceMock, setStoredAccountKeyMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
  getAccountWorkspaceMock: vi.fn(),
  setStoredAccountKeyMock: vi.fn(),
}));

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

vi.mock("../api/client", () => ({
  getAccountWorkspace: getAccountWorkspaceMock,
}));

vi.mock("../lib/accountSession", () => ({
  setStoredAccountKey: setStoredAccountKeyMock,
}));

describe("SignInPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns to the originating job when returnTo is present", async () => {
    const user = userEvent.setup();
    getAccountWorkspaceMock.mockResolvedValueOnce({
      profile: { account_key: "acct-1" },
      recent_jobs: [],
      saved_voices: [],
    });

    renderWithProviders(<SignInPage />, {
      initialEntries: ["/signin?returnTo=%2Fjobs%2Fjob-1%3Faccess_token%3Dtoken%26tab%3Dpreview"],
    });

    expect(screen.getByRole("link", { name: /back to current job/i })).toHaveAttribute(
      "href",
      "/jobs/job-1?access_token=token&tab=preview",
    );

    await user.type(screen.getByLabelText(/account key/i), "acct-1");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(setStoredAccountKeyMock).toHaveBeenCalledWith("acct-1");
      expect(navigateMock).toHaveBeenCalledWith("/jobs/job-1?access_token=token&tab=preview");
    });
  });

  it("falls back to the account page when no returnTo is present", async () => {
    const user = userEvent.setup();
    getAccountWorkspaceMock.mockResolvedValueOnce({
      profile: { account_key: "acct-1" },
      recent_jobs: [],
      saved_voices: [],
    });

    renderWithProviders(<SignInPage />, {
      initialEntries: ["/signin"],
    });

    await user.type(screen.getByLabelText(/account key/i), "acct-1");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(navigateMock).toHaveBeenCalledWith("/accounts/acct-1");
    });
  });
});
