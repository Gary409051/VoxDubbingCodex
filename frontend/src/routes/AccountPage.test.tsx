import { screen, render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";

import { I18nProvider } from "../i18n/I18nProvider";
import { AccountPage } from "./AccountPage";

const {
  deleteSavedVoiceMock,
  getAccountWorkspaceMock,
  clearStoredAccountKeyMock,
  setStoredAccountKeyMock,
  updateAccountProfileMock,
  updateSavedVoiceMock,
  uploadSavedVoiceSampleMock,
} = vi.hoisted(() => ({
  deleteSavedVoiceMock: vi.fn(),
  getAccountWorkspaceMock: vi.fn(),
  clearStoredAccountKeyMock: vi.fn(),
  setStoredAccountKeyMock: vi.fn(),
  updateAccountProfileMock: vi.fn(),
  updateSavedVoiceMock: vi.fn(),
  uploadSavedVoiceSampleMock: vi.fn(),
}));

vi.mock("../api/client", () => ({
  deleteSavedVoice: deleteSavedVoiceMock,
  getAccountWorkspace: getAccountWorkspaceMock,
  updateAccountProfile: updateAccountProfileMock,
  updateSavedVoice: updateSavedVoiceMock,
  uploadSavedVoiceSample: uploadSavedVoiceSampleMock,
}));

vi.mock("../lib/accountSession", () => ({
  clearStoredAccountKey: clearStoredAccountKeyMock,
  setStoredAccountKey: setStoredAccountKeyMock,
}));

describe("AccountPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getAccountWorkspaceMock.mockResolvedValue({
      profile: {
        account_key: "acceptance-demo",
        display_name: "",
        preferred_ui_locale: "en",
        default_target_language: "zh",
        default_mode: "studio",
      },
      recent_jobs: [
        {
          job_id: "job-anon",
          target_language: "zh",
          mode: "studio",
          is_anonymous: true,
          access_token: "secret-token",
          status: "PROCESSING",
          payment_status: "PENDING",
          unlock_status: "LOCKED",
          created_at: "2026-05-07T00:00:00Z",
          updated_at: "2026-05-07T00:00:00Z",
          preview_status: "PENDING",
        },
        {
          job_id: "job-account",
          target_language: "ja",
          mode: "instant",
          is_anonymous: false,
          access_token: null,
          status: "PROCESSING",
          payment_status: "PENDING",
          unlock_status: "LOCKED",
          created_at: "2026-05-07T00:00:00Z",
          updated_at: "2026-05-07T00:00:00Z",
          preview_status: "PENDING",
        },
      ],
      saved_voices: [],
    });
  });

  it("builds recent workspace links with access tokens for anonymous jobs only", async () => {
    render(
      <MemoryRouter initialEntries={["/accounts/acceptance-demo"]}>
        <I18nProvider>
          <Routes>
            <Route path="/accounts/:accountKey" element={<AccountPage />} />
          </Routes>
        </I18nProvider>
      </MemoryRouter>,
    );

    const links = await screen.findAllByRole("link", { name: /open workspace/i });
    expect(links[0]).toHaveAttribute("href", "/jobs/job-anon?access_token=secret-token");
    expect(links[1]).toHaveAttribute("href", "/jobs/job-account");
  });
});
