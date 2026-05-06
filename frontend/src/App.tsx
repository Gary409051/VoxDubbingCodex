import { Route, Routes, useLocation } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HomePage } from "./routes/HomePage";
import { AccountPage } from "./routes/AccountPage";
import { JobWorkspacePage } from "./routes/JobWorkspacePage";
import { LegalPage } from "./routes/LegalPage";
import { NewJobPage } from "./routes/NewJobPage";
import { PricingPage } from "./routes/PricingPage";
import { SignInPage } from "./routes/SignInPage";
import { WalletPage } from "./routes/WalletPage";

export function App() {
  const location = useLocation();

  return (
    <AppShell>
      <ErrorBoundary key={`${location.pathname}${location.search}`}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/jobs/new" element={<NewJobPage />} />
          <Route path="/jobs/:jobId" element={<JobWorkspacePage />} />
          <Route path="/accounts/:accountKey" element={<AccountPage />} />
          <Route path="/accounts/:accountKey/wallet" element={<WalletPage />} />
          <Route path="/pricing" element={<PricingPage />} />
          <Route path="/terms" element={<LegalPage />} />
          <Route path="/privacy" element={<LegalPage />} />
          <Route path="/disclaimer" element={<LegalPage />} />
        </Routes>
      </ErrorBoundary>
    </AppShell>
  );
}
