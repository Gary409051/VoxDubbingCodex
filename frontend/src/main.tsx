import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { I18nProvider } from "./i18n/I18nProvider";
import "./styles.css";

function renderBootError(message: string) {
  const root = document.getElementById("root");
  if (!root) return;
  root.innerHTML = `
    <section class="panel">
      <h1>Frontend boot error</h1>
      <p class="error-text">${message}</p>
    </section>
  `;
}

window.addEventListener("error", (event) => {
  const message = event.error instanceof Error ? event.error.message : String(event.message || "Unknown error");
  renderBootError(message);
});

window.addEventListener("unhandledrejection", (event) => {
  const reason = event.reason instanceof Error ? event.reason.message : String(event.reason || "Unknown rejection");
  renderBootError(reason);
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <I18nProvider>
        <App />
      </I18nProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
