import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { I18nProvider } from "../../i18n/I18nProvider";
import { NewJobPage } from "../../routes/NewJobPage";
import { JobEntryFlow } from "./JobEntryFlow";

const {
  createWorkspaceJobMock,
  getAccountWorkspaceMock,
  getStoredAccountKeyMock,
} = vi.hoisted(() => ({
  createWorkspaceJobMock: vi.fn(),
  getAccountWorkspaceMock: vi.fn(),
  getStoredAccountKeyMock: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  createWorkspaceJob: createWorkspaceJobMock,
  getAccountWorkspace: getAccountWorkspaceMock,
}));

vi.mock("../../lib/accountSession", () => ({
  getStoredAccountKey: getStoredAccountKeyMock,
}));

function renderInRouter(ui: ReactNode, initialEntries = ["/"]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <I18nProvider>{ui}</I18nProvider>
    </MemoryRouter>,
  );
}

function LocationProbe() {
  const location = useLocation();

  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });

  return { promise, resolve, reject };
}

describe("JobEntryFlow", () => {
  beforeEach(() => {
    createWorkspaceJobMock.mockReset();
    getAccountWorkspaceMock.mockReset();
    getStoredAccountKeyMock.mockReset();
  });

  it("keeps workflow choice hidden until upload and target language are both ready", async () => {
    const user = userEvent.setup();

    renderInRouter(<JobEntryFlow defaultTargetLanguage="" />);

    const sourceVideoInput = screen.getByLabelText(/choose source video/i);
    const targetLanguageInput = screen.getByLabelText(/target language/i);

    expect(screen.queryByRole("heading", { name: /choose your workflow/i })).not.toBeInTheDocument();

    await user.upload(sourceVideoInput, new File(["video"], "clip.mp4", { type: "video/mp4" }));
    expect(screen.queryByRole("heading", { name: /choose your workflow/i })).not.toBeInTheDocument();

    await user.selectOptions(targetLanguageInput, "fr");

    expect(screen.getByRole("heading", { name: /choose your workflow/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /automation/i })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /studio control/i })).toBeInTheDocument();
  });

  it("accepts a dropped source video into the upload frame", async () => {
    const user = userEvent.setup();

    renderInRouter(<JobEntryFlow defaultTargetLanguage="" />);

    const file = new File(["video"], "drop-test.mp4", { type: "video/mp4" });
    const targetLanguageInput = screen.getByLabelText(/target language/i);
    const dropzone = screen.getByLabelText(/choose source video/i).closest(".upload-dropzone");

    if (!dropzone) {
      throw new Error("Expected upload dropzone");
    }

    fireEvent.dragOver(dropzone, {
      dataTransfer: {
        types: ["Files"],
        files: [file],
      },
    });
    expect(dropzone).toHaveClass("drag-active");

    fireEvent.drop(dropzone, {
      dataTransfer: {
        files: [file],
      },
    });

    await user.selectOptions(targetLanguageInput, "fr");

    expect(screen.getByText("drop-test.mp4")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /choose your workflow/i })).toBeInTheDocument();
  });

  it("submits automation jobs into the preview route with the access token", async () => {
    const user = userEvent.setup();
    createWorkspaceJobMock.mockResolvedValue({
      job_id: "job-123",
      access_token: "token-abc",
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <I18nProvider>
          <Routes>
            <Route path="/" element={<JobEntryFlow defaultTargetLanguage="" />} />
            <Route path="/jobs/:jobId" element={<LocationProbe />} />
          </Routes>
        </I18nProvider>
      </MemoryRouter>,
    );

    const file = new File(["video"], "clip.mp4", { type: "video/mp4" });
    await user.upload(screen.getByLabelText(/choose source video/i), file);
    await user.selectOptions(screen.getByLabelText(/target language/i), "fr");
    await user.click(screen.getByRole("button", { name: /start automation/i }));

    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent("/jobs/job-123?access_token=token-abc&tab=preview");
    });

    expect(createWorkspaceJobMock).toHaveBeenCalledWith(
      expect.objectContaining({
        targetLanguage: "fr",
        mode: "instant",
        file,
      }),
    );
  });

  it("keeps studio-control submissions on the base workspace route", async () => {
    const user = userEvent.setup();
    createWorkspaceJobMock.mockResolvedValue({
      job_id: "job-123",
      access_token: "token-abc",
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <I18nProvider>
          <Routes>
            <Route path="/" element={<JobEntryFlow defaultTargetLanguage="" />} />
            <Route path="/jobs/:jobId" element={<LocationProbe />} />
          </Routes>
        </I18nProvider>
      </MemoryRouter>,
    );

    const file = new File(["video"], "clip.mp4", { type: "video/mp4" });
    await user.upload(screen.getByLabelText(/choose source video/i), file);
    await user.selectOptions(screen.getByLabelText(/target language/i), "fr");
    await user.click(screen.getByRole("radio", { name: /studio control/i }));
    await user.click(screen.getByRole("button", { name: /start studio control/i }));

    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent("/jobs/job-123?access_token=token-abc");
    });

    expect(createWorkspaceJobMock).toHaveBeenCalledWith(
      expect.objectContaining({
        targetLanguage: "fr",
        mode: "studio",
        file,
      }),
    );
  });

  it("surfaces a specific submission error message when available", async () => {
    const user = userEvent.setup();
    createWorkspaceJobMock.mockRejectedValue(new Error("Backend said no"));

    renderInRouter(<JobEntryFlow defaultTargetLanguage="" />);

    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.selectOptions(screen.getByLabelText(/target language/i), "fr");
    await user.click(screen.getByRole("button", { name: /start automation/i }));

    expect(await screen.findByText("Backend said no")).toBeInTheDocument();
  });

  it("moves between workflow choices with arrow keys", async () => {
    const user = userEvent.setup();

    renderInRouter(<JobEntryFlow defaultTargetLanguage="" />);

    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.selectOptions(screen.getByLabelText(/target language/i), "fr");

    const automation = screen.getByRole("radio", { name: /automation/i });
    const studio = screen.getByRole("radio", { name: /studio control/i });

    automation.focus();
    await user.keyboard("{ArrowRight}");

    expect(studio).toBeChecked();
    expect(studio).toHaveFocus();

    await user.keyboard("{ArrowLeft}");

    expect(automation).toBeChecked();
    expect(automation).toHaveFocus();
  });

  it("uses the current mode-specific submit label as the button accessible name", async () => {
    const user = userEvent.setup();

    renderInRouter(<JobEntryFlow defaultTargetLanguage="" />);

    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.selectOptions(screen.getByLabelText(/target language/i), "fr");

    expect(screen.getByRole("button", { name: /start automation/i })).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: /studio control/i }));

    expect(screen.getByRole("button", { name: /start studio control/i })).toBeInTheDocument();
  });

  it("hydrates stored account defaults into the shared flow on the new job page", async () => {
    const user = userEvent.setup();
    getStoredAccountKeyMock.mockReturnValue("acct_saved");
    getAccountWorkspaceMock.mockResolvedValue({
      profile: {
        default_target_language: "fr",
        default_mode: "studio",
      },
    });

    renderInRouter(<NewJobPage />);

    await waitFor(() => {
      expect(screen.getByLabelText(/target language/i)).toHaveValue("fr");
    });

    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));

    await waitFor(() => {
      expect(screen.getByRole("radio", { name: /studio control/i })).toBeChecked();
    });

    expect(getAccountWorkspaceMock).toHaveBeenCalledWith("acct_saved");
  });

  it("applies late async defaults to untouched fields even after upload begins", async () => {
    const user = userEvent.setup();
    const accountRequest = deferred<{
      profile: { default_target_language: string; default_mode: "instant" | "studio" };
    }>();

    getStoredAccountKeyMock.mockReturnValue("acct_saved");
    getAccountWorkspaceMock.mockReturnValue(accountRequest.promise);

    renderInRouter(<NewJobPage />);

    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));

    accountRequest.resolve({
      profile: {
        default_target_language: "fr",
        default_mode: "studio",
      },
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/target language/i)).toHaveValue("fr");
    });

    expect(screen.getByRole("radio", { name: /studio control/i })).toBeChecked();
  });

  it("does not overwrite fields the user already changed before async defaults resolve", async () => {
    const user = userEvent.setup();
    const accountRequest = deferred<{
      profile: { default_target_language: string; default_mode: "instant" | "studio" };
    }>();

    getStoredAccountKeyMock.mockReturnValue("acct_saved");
    getAccountWorkspaceMock.mockReturnValue(accountRequest.promise);

    renderInRouter(<NewJobPage />);

    const targetLanguageInput = screen.getByLabelText(/target language/i);
    await user.selectOptions(targetLanguageInput, "es");
    await user.upload(screen.getByLabelText(/choose source video/i), new File(["video"], "clip.mp4", { type: "video/mp4" }));
    await user.click(screen.getByRole("radio", { name: /studio control/i }));

    accountRequest.resolve({
      profile: {
        default_target_language: "fr",
        default_mode: "instant",
      },
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/target language/i)).toHaveValue("es");
    });

    expect(screen.getByRole("radio", { name: /studio control/i })).toBeChecked();
  });
});
