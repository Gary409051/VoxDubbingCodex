# Studio Control Redesign Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the redesigned dark landing flow, the upload-then-mode-choice entry path, and the first extracted Studio Control shell that later checkpoint steps can plug into cleanly.

**Architecture:** Keep the existing Vite + React app, but stop growing the current giant route files. Introduce a shared job-entry component for both `/` and `/jobs/new`, add a small frontend test harness, and extract a studio-shell layer that wraps the existing workspace data with a left step rail, persistent media area, adaptive right rail, and sticky action bar.

**Tech Stack:** React 18, TypeScript, React Router, Vite, Vitest, Testing Library, existing fetch client, existing CSS stylesheet

---

## Scope Split

The approved spec spans several independent subsystems, so implementation should be split into multiple plans. This plan covers only the foundation slice:

- dark landing redesign
- upload-first intake flow
- post-upload mode choice
- dark shell refresh
- first Studio Control shell extraction

Follow-on plans should handle:

1. Step 1 diarization + segmentation editor
2. Steps 2-4 checkpoint internals
3. Review Results controlled-preview experience
4. Segment Workbench repositioning
5. Final payment/unlock polish inside the new shell

## File Structure

### New files in this plan

- `frontend/src/components/intake/JobEntryFlow.tsx`
  - Shared upload-first entry flow used by the landing page and `/jobs/new`
- `frontend/src/components/intake/ModeChoicePanel.tsx`
  - Side-by-side Automation vs Studio Control comparison panel
- `frontend/src/components/studio/StudioWorkspaceShell.tsx`
  - Top-level layout for the redesigned Studio Control workspace
- `frontend/src/components/studio/StudioStepRail.tsx`
  - Left vertical checkpoint rail
- `frontend/src/components/studio/StudioMediaDeck.tsx`
  - Persistent original/TTS media area shell
- `frontend/src/components/studio/StudioContextRail.tsx`
  - Adaptive right rail
- `frontend/src/components/studio/StudioActionBar.tsx`
  - Sticky bottom-right progression bar
- `frontend/src/lib/studioWorkflow.ts`
  - UI-only step definitions and mapping helpers
- `frontend/src/test/setup.ts`
  - Vitest DOM setup
- `frontend/src/test/renderWithProviders.tsx`
  - Shared router + i18n render helper
- `frontend/src/components/AppShell.test.tsx`
  - Shared shell navigation regression coverage
- `frontend/src/routes/HomePage.test.tsx`
  - Landing flow test coverage
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Studio shell smoke coverage

### Existing files modified in this plan

- `frontend/package.json`
  - Add test scripts and frontend test dependencies
- `frontend/vite.config.ts`
  - Add Vitest config
- `frontend/src/components/AppShell.tsx`
  - Dark professional shell and simplified top-level nav
- `frontend/src/routes/HomePage.tsx`
  - Replace current hero console with concise upload-first landing
- `frontend/src/routes/NewJobPage.tsx`
  - Reuse the shared entry component instead of maintaining a separate form dump
- `frontend/src/routes/JobWorkspacePage.tsx`
  - Wrap existing workspace data in the new Studio shell, while preserving current business logic
- `frontend/src/i18n/translations.ts`
  - Add copy for the new landing, mode choice, step rail, and shell
- `frontend/src/styles.css`
  - Replace current warm-light surface system with dark landing + dark studio shell tokens and component styles

## Task 1: Add a Frontend Test Harness

**Files:**
- Create: `frontend/src/test/setup.ts`
- Create: `frontend/src/test/renderWithProviders.tsx`
- Modify: `frontend/package.json`
- Modify: `frontend/vite.config.ts`
- Test: `frontend/src/routes/HomePage.test.tsx`

- [ ] **Step 1: Write a failing landing smoke test**

Create `frontend/src/routes/HomePage.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { HomePage } from "./HomePage";
import { renderWithProviders } from "../test/renderWithProviders";

describe("HomePage", () => {
  it("shows the upload-first entry actions", () => {
    renderWithProviders(<HomePage />);

    expect(screen.getByRole("heading", { name: /dub your videos into another language/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/target language/i)).toBeInTheDocument();
    expect(screen.getByText(/automation/i)).toBeInTheDocument();
    expect(screen.getByText(/studio control/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the test to verify the harness is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npx vitest run src/routes/HomePage.test.tsx
```

Expected: fail because `vitest`, `@testing-library/react`, and `renderWithProviders` are not set up yet.

- [ ] **Step 3: Add the test dependencies and config**

Install the test stack:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm install -D vitest @testing-library/react @testing-library/jest-dom @testing-library/user-event jsdom
```

Update `frontend/package.json` scripts:

```json
{
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit -p tsconfig.app.json && vite build",
    "preview": "vite preview",
    "test": "vitest run",
    "test:watch": "vitest"
  }
}
```

Update `frontend/vite.config.ts`:

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.ts",
  },
});
```

- [ ] **Step 4: Add the shared test helpers**

Create `frontend/src/test/setup.ts`:

```ts
import "@testing-library/jest-dom/vitest";
```

Create `frontend/src/test/renderWithProviders.tsx`:

```tsx
import { ReactElement } from "react";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { I18nProvider } from "../i18n/I18nProvider";

export function renderWithProviders(ui: ReactElement, initialEntries = ["/"]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <I18nProvider>{ui}</I18nProvider>
    </MemoryRouter>,
  );
}
```

- [ ] **Step 5: Run the landing smoke test again**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/HomePage.test.tsx
```

Expected: the test runner starts successfully, and the assertion now fails on missing redesigned landing content rather than missing tooling.

## Task 2: Build the Shared Upload-First Entry Flow

**Files:**
- Create: `frontend/src/components/intake/JobEntryFlow.tsx`
- Create: `frontend/src/components/intake/ModeChoicePanel.tsx`
- Modify: `frontend/src/routes/HomePage.tsx`
- Modify: `frontend/src/routes/NewJobPage.tsx`
- Modify: `frontend/src/i18n/translations.ts`
- Test: `frontend/src/routes/HomePage.test.tsx`

- [ ] **Step 1: Expand the failing test to describe the new flow**

Replace `frontend/src/routes/HomePage.test.tsx` with:

```tsx
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HomePage } from "./HomePage";
import { renderWithProviders } from "../test/renderWithProviders";

describe("HomePage", () => {
  it("reveals the mode choice only after upload and target language are ready", async () => {
    const user = userEvent.setup();
    renderWithProviders(<HomePage />);

    const file = new File(["video"], "scene.mp4", { type: "video/mp4" });
    const input = screen.getByLabelText(/choose source video/i);
    await user.upload(input, file);

    const target = screen.getByLabelText(/target language/i);
    await user.clear(target);
    await user.type(target, "fr");

    expect(screen.getByRole("heading", { name: /choose your workflow/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /automation/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /studio control/i })).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the test and verify it fails on the current landing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/HomePage.test.tsx
```

Expected: fail because the current landing page does not yet contain the upload-first flow or the delayed mode-choice panel.

- [ ] **Step 3: Create the shared entry-flow components**

Create `frontend/src/components/intake/ModeChoicePanel.tsx`:

```tsx
import type { JobMode } from "../../types";

type Props = {
  mode: JobMode;
  onModeChange: (mode: JobMode) => void;
  t: (key: string) => string;
};

export function ModeChoicePanel({ mode, onModeChange, t }: Props) {
  return (
    <section className="mode-choice-panel" aria-label={t("entryModeChoiceTitle")}>
      <header className="stack compact">
        <p className="eyebrow">{t("entryModeChoiceEyebrow")}</p>
        <h2>{t("entryModeChoiceTitle")}</h2>
        <p className="muted">{t("entryModeChoiceBody")}</p>
      </header>
      <div className="mode-choice-grid">
        <button
          type="button"
          className={`mode-choice-card ${mode === "instant" ? "active" : ""}`}
          onClick={() => onModeChange("instant")}
        >
          <strong>{t("entryModeInstantTitle")}</strong>
          <span>{t("entryModeInstantBody")}</span>
        </button>
        <button
          type="button"
          className={`mode-choice-card ${mode === "studio" ? "active" : ""}`}
          onClick={() => onModeChange("studio")}
        >
          <strong>{t("entryModeStudioTitle")}</strong>
          <span>{t("entryModeStudioBody")}</span>
        </button>
      </div>
    </section>
  );
}
```

Create `frontend/src/components/intake/JobEntryFlow.tsx`:

```tsx
import { FormEvent, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { createWorkspaceJob } from "../../api/client";
import { useI18n } from "../../i18n/I18nProvider";
import type { JobMode } from "../../types";
import { ModeChoicePanel } from "./ModeChoicePanel";

type Props = {
  accountKey?: string;
  dense?: boolean;
};

export function JobEntryFlow({ accountKey = "", dense = false }: Props) {
  const { locale, t } = useI18n();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [targetLanguage, setTargetLanguage] = useState("zh");
  const [mode, setMode] = useState<JobMode>("instant");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canChooseMode = Boolean(file && targetLanguage.trim());
  const submitLabel = useMemo(() => (mode === "studio" ? t("entryStartStudio") : t("entryStartAutomation")), [mode, t]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError(t("entryChooseFileError"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const job = await createWorkspaceJob({
        sourceLanguage: "auto",
        targetLanguage,
        mode,
        uiLocale: locale,
        accountKey,
        file,
      });
      const search = job.access_token ? `?access_token=${encodeURIComponent(job.access_token)}` : "";
      navigate(`/jobs/${job.job_id}${search}`);
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : t("entryCreateError"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className={`entry-flow ${dense ? "dense" : ""}`} onSubmit={handleSubmit}>
      <label className="entry-upload-tile">
        <span>{t("entryChooseSourceVideo")}</span>
        <input
          aria-label={t("entryChooseSourceVideo")}
          type="file"
          accept="video/*"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <strong>{file ? file.name : t("entryDropzoneHint")}</strong>
      </label>

      <label className="stack">
        <span>{t("uploadTargetLanguage")}</span>
        <input aria-label={t("uploadTargetLanguage")} value={targetLanguage} onChange={(event) => setTargetLanguage(event.target.value)} />
      </label>

      {canChooseMode ? <ModeChoicePanel mode={mode} onModeChange={setMode} t={t} /> : null}

      {error ? <p className="error-text">{error}</p> : null}

      <button className="button primary" type="submit" disabled={!canChooseMode || submitting}>
        {submitting ? t("working") : submitLabel}
      </button>
    </form>
  );
}
```

- [ ] **Step 4: Rewire the landing and `/jobs/new` to the shared component**

Update `frontend/src/routes/HomePage.tsx`:

```tsx
import { JobEntryFlow } from "../components/intake/JobEntryFlow";
import { useI18n } from "../i18n/I18nProvider";

export function HomePage() {
  const { t } = useI18n();

  return (
    <section className="landing-v2">
      <div className="landing-v2-copy">
        <p className="eyebrow">{t("brand")}</p>
        <h1>{t("homeTitle")}</h1>
        <p className="landing-subtitle">{t("homeSubtitle")}</p>
      </div>
      <JobEntryFlow />
    </section>
  );
}
```

Update `frontend/src/routes/NewJobPage.tsx`:

```tsx
import { useEffect, useState } from "react";

import { getAccountWorkspace } from "../api/client";
import { JobEntryFlow } from "../components/intake/JobEntryFlow";
import { useI18n } from "../i18n/I18nProvider";
import { getStoredAccountKey } from "../lib/accountSession";

export function NewJobPage() {
  const { t } = useI18n();
  const [accountKey, setAccountKey] = useState("");

  useEffect(() => {
    const stored = getStoredAccountKey();
    if (!stored) return;
    setAccountKey(stored);
    void getAccountWorkspace(stored).catch(() => undefined);
  }, []);

  return (
    <section className="entry-page">
      <div className="stack">
        <p className="eyebrow">{t("uploadTitle")}</p>
        <h1>{t("uploadPageTitle")}</h1>
        <p className="muted">{t("uploadPageSubtitle")}</p>
      </div>
      <JobEntryFlow accountKey={accountKey} dense />
    </section>
  );
}
```

- [ ] **Step 5: Add the new copy and run the test**

Add these keys to `frontend/src/i18n/translations.ts`:

```ts
entryChooseSourceVideo: "Choose source video",
entryDropzoneHint: "Upload a source file to continue",
entryModeChoiceEyebrow: "Workflow",
entryModeChoiceTitle: "Choose your workflow",
entryModeChoiceBody: "Automation is the fast path. Studio Control adds guided checkpoints before payment.",
entryModeInstantTitle: "Automation",
entryModeInstantBody: "Fastest route to a preview and unlock decision.",
entryModeStudioTitle: "Studio Control",
entryModeStudioBody: "Review speakers, text, voices, and flagged segments before you buy.",
entryStartAutomation: "Start automation",
entryStartStudio: "Open Studio Control",
entryChooseFileError: "Please choose a source video.",
entryCreateError: "Failed to create the job.",
```

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/HomePage.test.tsx
```

Expected: pass.

## Task 3: Refresh the Shared Dark Shell and Global Tokens

**Files:**
- Modify: `frontend/src/components/AppShell.tsx`
- Modify: `frontend/src/styles.css`
- Test: `frontend/src/components/AppShell.test.tsx`

- [ ] **Step 1: Add a failing shell test for concise navigation**

Create `frontend/src/components/AppShell.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AppShell } from "./AppShell";
import { renderWithProviders } from "../test/renderWithProviders";

describe("AppShell", () => {
  it("keeps product navigation concise and legal links in the footer", () => {
    renderWithProviders(
      <AppShell>
        <div>Body</div>
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: /upload/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /pricing/i })).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/terms/i);
  });
});
```

- [ ] **Step 2: Run the shell test and verify the footer landmark fails**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/AppShell.test.tsx
```

Expected: fail because the footer does not yet expose the final dark-shell semantics and styling assumptions we want to codify.

- [ ] **Step 3: Simplify the shell markup for the redesign**

Update `frontend/src/components/AppShell.tsx`:

```tsx
export function AppShell({ children }: { children: React.ReactNode }) {
  const { locale, setLocale, t } = useI18n();
  const [accountKey, setAccountKey] = useState(() => getStoredAccountKey());

  useEffect(() => onStoredAccountKeyChange(() => setAccountKey(getStoredAccountKey())), []);

  return (
    <div className="app-shell dark-shell">
      <header className="topbar">
        <div className="topbar-primary">
          <Link to="/" className="brand brand-lockup">
            <span className="brand-mark" aria-hidden="true">VD</span>
            <span className="brand-copy">
              <strong>{t("brand")}</strong>
              <span>{t("appTagline")}</span>
            </span>
          </Link>
          <nav className="primary-nav" aria-label={t("workspaceTitle")}>
            <Link to="/jobs/new">{t("navNewJob")}</Link>
            <Link to="/pricing">{t("navPricing")}</Link>
          </nav>
        </div>

        <div className="topbar-actions">
          <label className="locale-switcher">
            <span>UI</span>
            <select value={locale} onChange={(event) => setLocale(event.target.value as typeof locale)}>
              <option value="en">English</option>
              <option value="zh-Hans">简体中文</option>
            </select>
          </label>
          {accountKey ? (
            <>
              <Link className="account-pill" to={`/accounts/${encodeURIComponent(accountKey)}`}>
                <span className="account-pill-label">{t("navAccount")}</span>
                <strong>{accountKey}</strong>
              </Link>
              <button className="button secondary" type="button" onClick={() => clearStoredAccountKey()}>
                {t("navSignOut")}
              </button>
            </>
          ) : (
            <Link className="button ghost" to="/signin">{t("navSignIn")}</Link>
          )}
        </div>
      </header>

      <main className="page-shell">{children}</main>

      <footer className="page-footer" role="contentinfo">
        <p className="footer-copy">{t("footerStudioNote")}</p>
        <div className="footer-links">
          <Link to="/pricing">{t("navPricing")}</Link>
          <Link to="/terms">{t("navTerms")}</Link>
          <Link to="/privacy">{t("navPrivacy")}</Link>
          <Link to="/disclaimer">{t("navDisclaimer")}</Link>
        </div>
      </footer>
    </div>
  );
}
```

- [ ] **Step 4: Replace the global tokens with the dark redesign baseline**

Update the top of `frontend/src/styles.css`:

```css
:root {
  color-scheme: dark;
  font-family: Inter, "Noto Sans SC", "PingFang SC", "Microsoft YaHei", ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --bg: #091019;
  --bg-alt: #0f1723;
  --surface: #111b29;
  --surface-elevated: #162232;
  --surface-subtle: #0d1622;
  --border: #233246;
  --border-strong: #31445d;
  --text: #f4f7fb;
  --text-muted: #98a8bb;
  --accent: #4c7dff;
  --accent-strong: #7aa2ff;
  --accent-soft: rgba(76, 125, 255, 0.14);
  --success: #31c48d;
  --warning: #f5b942;
  --danger: #ff6b6b;
  --shadow-sm: 0 2px 10px rgba(0, 0, 0, 0.22);
  --shadow-md: 0 18px 40px rgba(0, 0, 0, 0.28);
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
}

body {
  margin: 0;
  background: radial-gradient(circle at top, #132032 0%, #091019 56%, #070d14 100%);
  color: var(--text);
}
```

Add dark shell structure styles:

```css
.topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 18px 24px;
  border-bottom: 1px solid var(--border);
  background: rgba(9, 16, 25, 0.84);
  backdrop-filter: blur(18px);
}

.page-footer {
  max-width: 1320px;
  margin: 0 auto;
  padding: 0 24px 28px;
  display: grid;
  gap: 12px;
}
```

- [ ] **Step 5: Run both tests**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/HomePage.test.tsx src/components/AppShell.test.tsx
```

Expected: both tests pass.

## Task 4: Extract Studio Workflow Metadata and Shell Components

**Files:**
- Create: `frontend/src/lib/studioWorkflow.ts`
- Create: `frontend/src/components/studio/StudioStepRail.tsx`
- Create: `frontend/src/components/studio/StudioMediaDeck.tsx`
- Create: `frontend/src/components/studio/StudioContextRail.tsx`
- Create: `frontend/src/components/studio/StudioActionBar.tsx`
- Create: `frontend/src/components/studio/StudioWorkspaceShell.tsx`
- Test: `frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Write a failing workspace-shell smoke test**

Create `frontend/src/routes/JobWorkspacePage.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { JobWorkspacePage } from "./JobWorkspacePage";
import { renderWithProviders } from "../test/renderWithProviders";

vi.mock("../api/client", () => ({
  getWorkspaceJob: vi.fn().mockResolvedValue({
    job_id: "job-1",
    status: "DONE",
    source_language: "en",
    target_language: "fr",
    profile: "default",
    mode: "studio",
    ui_locale: "en",
    is_anonymous: true,
    account_key: null,
    access_token: "token",
    expires_at: null,
    created_at: "2026-05-07T00:00:00Z",
    updated_at: "2026-05-07T00:00:00Z",
    speaker_count: 2,
    segment_count: 8,
    estimated_dubbed_duration_seconds: 48,
    progress: {
      current_stage: "TRANSCRIBE",
      current_status: "DONE",
      current_action: "Awaiting review",
      completed_stages: ["DIARIZE"],
      pending_stage: "TRANSLATE",
      requires_review: true,
    },
    preview: {
      status: "PENDING",
      uri: null,
      is_watermarked: true,
    },
    unlock: {
      payment_status: "PENDING",
      unlock_status: "LOCKED",
      full_result_locked: true,
    },
    quote: {
      currency: "USD",
      pricing_stage: "estimated",
      dubbed_duration_seconds: 48,
      cloned_speaker_count: 0,
      available_credits: 0,
      dubbing_charge: 1.43,
      cloning_charge: 0,
      credits_applied: 0,
      total_charge: 1.43,
      amount_due: 1.43,
    },
  }),
}));

describe("JobWorkspacePage", () => {
  it("shows the studio step rail and media shell for studio jobs", async () => {
    renderWithProviders(<JobWorkspacePage />, ["/jobs/job-1?access_token=token"]);

    expect(await screen.findByText(/step 1/i)).toBeInTheDocument();
    expect(screen.getByText(/diarization and segmentation/i)).toBeInTheDocument();
    expect(screen.getByText(/original audio/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the workspace test and verify it fails**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: fail because the new shell components and step copy do not exist yet.

- [ ] **Step 3: Define the studio workflow model**

Create `frontend/src/lib/studioWorkflow.ts`:

```ts
import type { WorkspaceJobView } from "../types";

export type StudioStepId =
  | "diarization"
  | "transcription"
  | "translation"
  | "voices"
  | "review"
  | "unlock";

export type StudioStepState = "locked" | "ready" | "processing" | "complete" | "attention";

export type StudioStepDefinition = {
  id: StudioStepId;
  index: number;
  labelKey: string;
  titleKey: string;
};

export const STUDIO_STEPS: StudioStepDefinition[] = [
  { id: "diarization", index: 1, labelKey: "studioStep1Label", titleKey: "studioStep1Title" },
  { id: "transcription", index: 2, labelKey: "studioStep2Label", titleKey: "studioStep2Title" },
  { id: "translation", index: 3, labelKey: "studioStep3Label", titleKey: "studioStep3Title" },
  { id: "voices", index: 4, labelKey: "studioStep4Label", titleKey: "studioStep4Title" },
  { id: "review", index: 5, labelKey: "studioStep5Label", titleKey: "studioStep5Title" },
  { id: "unlock", index: 6, labelKey: "studioStep6Label", titleKey: "studioStep6Title" },
];

export function deriveStudioCurrentStep(job: WorkspaceJobView): StudioStepId {
  if (job.unlock.unlock_status === "UNLOCKED") return "unlock";
  if (job.preview.status === "READY") return "review";
  if (job.progress.current_stage?.includes("VOICE") || job.progress.current_stage?.includes("TTS")) return "voices";
  if (job.progress.current_stage?.includes("TRANSLATE")) return "translation";
  if (job.progress.current_stage?.includes("TRANSCR")) return "transcription";
  return "diarization";
}
```

- [ ] **Step 4: Create the new shell components**

Create `frontend/src/components/studio/StudioStepRail.tsx`:

```tsx
import { STUDIO_STEPS, type StudioStepId } from "../../lib/studioWorkflow";

type Props = {
  currentStep: StudioStepId;
  t: (key: string) => string;
};

export function StudioStepRail({ currentStep, t }: Props) {
  return (
    <aside className="studio-step-rail">
      {STUDIO_STEPS.map((step) => (
        <div key={step.id} className={`studio-step ${currentStep === step.id ? "active" : ""}`}>
          <span className="studio-step-index">{step.index}</span>
          <div>
            <strong>{t(step.titleKey)}</strong>
            <span>{t(step.labelKey)}</span>
          </div>
        </div>
      ))}
    </aside>
  );
}
```

Create `frontend/src/components/studio/StudioMediaDeck.tsx`:

```tsx
type Props = {
  showTtsPlayer: boolean;
  t: (key: string) => string;
};

export function StudioMediaDeck({ showTtsPlayer, t }: Props) {
  return (
    <section className="studio-media-deck">
      <div className="studio-player-card">
        <div className="studio-player-header">
          <strong>{t("studioOriginalAudio")}</strong>
          <span>{t("studioWaveformPlaceholder")}</span>
        </div>
        <div className="waveform-placeholder" />
      </div>
      {showTtsPlayer ? (
        <div className="studio-player-card">
          <div className="studio-player-header">
            <strong>{t("studioGeneratedAudio")}</strong>
            <span>{t("studioExclusivePlaybackNote")}</span>
          </div>
          <div className="waveform-placeholder secondary" />
        </div>
      ) : null}
    </section>
  );
}
```

Create `frontend/src/components/studio/StudioContextRail.tsx`:

```tsx
import type { WorkspaceJobView } from "../../types";

export function StudioContextRail({ job, t }: { job: WorkspaceJobView; t: (key: string) => string }) {
  return (
    <aside className="studio-context-rail">
      <div className="panel stack compact">
        <p className="eyebrow">{t("studioContextTitle")}</p>
        <strong>{job.target_language.toUpperCase()}</strong>
        <span>{t("studioContextSegments")}: {job.segment_count}</span>
        <span>{t("studioContextSpeakers")}: {job.speaker_count}</span>
      </div>
    </aside>
  );
}
```

Create `frontend/src/components/studio/StudioActionBar.tsx`:

```tsx
export function StudioActionBar({ t }: { t: (key: string) => string }) {
  return (
    <div className="studio-action-bar">
      <button type="button" className="button secondary">{t("studioBack")}</button>
      <button type="button" className="button secondary">{t("studioSaveDraft")}</button>
      <button type="button" className="button primary">{t("studioApproveContinue")}</button>
    </div>
  );
}
```

Create `frontend/src/components/studio/StudioWorkspaceShell.tsx`:

```tsx
import type { ReactNode } from "react";

import type { WorkspaceJobView } from "../../types";
import { deriveStudioCurrentStep } from "../../lib/studioWorkflow";
import { StudioActionBar } from "./StudioActionBar";
import { StudioContextRail } from "./StudioContextRail";
import { StudioMediaDeck } from "./StudioMediaDeck";
import { StudioStepRail } from "./StudioStepRail";

type Props = {
  job: WorkspaceJobView;
  children: ReactNode;
  showTtsPlayer: boolean;
  t: (key: string) => string;
};

export function StudioWorkspaceShell({ job, children, showTtsPlayer, t }: Props) {
  const currentStep = deriveStudioCurrentStep(job);

  return (
    <section className="studio-shell-v2">
      <StudioMediaDeck showTtsPlayer={showTtsPlayer} t={t} />
      <div className="studio-body">
        <StudioStepRail currentStep={currentStep} t={t} />
        <div className="studio-main">{children}</div>
        <StudioContextRail job={job} t={t} />
      </div>
      <StudioActionBar t={t} />
    </section>
  );
}
```

- [ ] **Step 5: Add the new copy and rerun the test**

Add these keys to `frontend/src/i18n/translations.ts`:

```ts
studioStep1Label: "Review speaker attribution and timing ranges",
studioStep1Title: "Diarization and segmentation",
studioStep2Label: "Review transcript text before translation",
studioStep2Title: "Transcription",
studioStep3Label: "Review translated lines before dubbing",
studioStep3Title: "Translation",
studioStep4Label: "Assign voices and adjust line delivery tags",
studioStep4Title: "Voices and TTS",
studioStep5Label: "Inspect preview ranges and flagged lines",
studioStep5Title: "Review results",
studioStep6Label: "Unlock full playback and export",
studioStep6Title: "Payment and unlock",
studioOriginalAudio: "Original audio",
studioGeneratedAudio: "Generated audio",
studioWaveformPlaceholder: "Waveform and range controls",
studioExclusivePlaybackNote: "Playing one source pauses the other",
studioContextTitle: "Current job",
studioContextSegments: "Segments",
studioContextSpeakers: "Speakers",
studioBack: "Back",
studioSaveDraft: "Save draft",
studioApproveContinue: "Approve and continue",
```

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: the test still fails, but now on `JobWorkspacePage` not yet consuming the shell.

## Task 5: Bridge the Existing Workspace Data into the New Studio Shell

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/styles.css`
- Test: `frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Add a small integration test assertion for the review action bar**

Extend `frontend/src/routes/JobWorkspacePage.test.tsx` with:

```tsx
expect(screen.getByRole("button", { name: /approve and continue/i })).toBeInTheDocument();
```

- [ ] **Step 2: Run the integration test and confirm the shell is still not wired**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: fail because the current route still renders the old workspace framing.

- [ ] **Step 3: Wrap studio jobs in the new shell**

Near the top of `frontend/src/routes/JobWorkspacePage.tsx`, add:

```tsx
import { StudioWorkspaceShell } from "../components/studio/StudioWorkspaceShell";
```

Then, after the loading/error guards and before the existing large return body, derive the shell flags:

```tsx
const showStudioShell = job?.mode === "studio";
const showTtsPlayer = activeTab === "preview" || activeTab === "workbench" || selectedWorkbenchSegmentId !== null;
```

Replace the top-level return shape with:

```tsx
if (!job) {
  return <section className="panel stack"><p>{t("working")}</p></section>;
}

const workspaceBody = renderLegacyWorkspaceBody();

if (showStudioShell) {
  return (
    <StudioWorkspaceShell job={job} showTtsPlayer={showTtsPlayer} t={t}>
      {workspaceBody}
    </StudioWorkspaceShell>
  );
}

return workspaceBody;
```

When moving the existing JSX into `workspaceBody`, keep current data-loading logic intact. Do not rewrite business logic in this plan; only change the outer framing.

- [ ] **Step 4: Add the first shell layout styles**

Append to `frontend/src/styles.css`:

```css
.studio-shell-v2 {
  display: grid;
  gap: 18px;
}

.studio-media-deck {
  display: grid;
  gap: 12px;
}

.studio-player-card {
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--surface);
  padding: 16px;
  box-shadow: var(--shadow-sm);
}

.waveform-placeholder {
  min-height: 92px;
  border-radius: 10px;
  background: linear-gradient(180deg, rgba(76, 125, 255, 0.16), rgba(76, 125, 255, 0.03));
  border: 1px solid rgba(76, 125, 255, 0.22);
}

.studio-body {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr) 280px;
  gap: 18px;
  align-items: start;
}

.studio-step-rail,
.studio-context-rail {
  position: sticky;
  top: 88px;
}

.studio-step {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
}

.studio-step.active {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.studio-action-bar {
  position: sticky;
  bottom: 16px;
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 12px 16px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: rgba(17, 27, 41, 0.92);
  backdrop-filter: blur(12px);
}
```

Immediately above that block, extract the current returned workspace JSX into a `renderLegacyWorkspaceBody()` helper without changing its internals. The function should return the route’s current workspace tree exactly as it exists today, including the current tab navigation, panel sections, preview/payment UI, and sidebars.

- [ ] **Step 5: Run the integration test and a production build**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
npm run build
```

Expected:

- the workspace test passes
- the production build succeeds

## Task 6: Verify the Foundation Slice End-to-End

**Files:**
- Verify only

- [ ] **Step 1: Run the full frontend test suite**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test
```

Expected: all frontend tests pass.

- [ ] **Step 2: Run the frontend build**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run build
```

Expected: build passes with no TypeScript errors.

- [ ] **Step 3: Run the backend regression suite**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest
```

Expected: existing backend tests remain green.

- [ ] **Step 4: Manual browser verification**

Open the app and verify:

1. landing page is dark and concise
2. upload + target language are the first actions
3. mode choice appears only after the upload/language prerequisites are satisfied
4. Studio job opens in the new shell
5. original media deck is visible
6. left step rail, right context rail, and sticky action bar render together

- [ ] **Step 5: Commit the slice**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/package.json frontend/vite.config.ts frontend/src/components/AppShell.tsx frontend/src/components/intake frontend/src/components/studio frontend/src/i18n/translations.ts frontend/src/lib/studioWorkflow.ts frontend/src/routes/HomePage.tsx frontend/src/routes/HomePage.test.tsx frontend/src/routes/JobWorkspacePage.test.tsx frontend/src/routes/JobWorkspacePage.tsx frontend/src/routes/NewJobPage.tsx frontend/src/styles.css frontend/src/test
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add redesigned landing flow and studio shell"
```

## Self-Review Checklist

- Spec coverage in this slice:
  - landing redesign: covered
  - upload-first entry path: covered
  - mode choice after upload/language: covered
  - dark shell refresh: covered
  - Studio shell extraction: covered
  - detailed Step 1-5 internals: intentionally deferred to later plans
- No placeholders remain in the implementation steps
- New type and component names are consistent across tasks

## Follow-On Plans

After this plan lands, write the next plan for:

1. Step 1 diarization + segmentation editor with two-lane waveform overlays
2. Step 2 and Step 3 continuous-reading review surfaces
3. Step 4 speaker-level voice assignment plus segment-level TTS tags
4. Review Results controlled preview and Segment Workbench entry model
