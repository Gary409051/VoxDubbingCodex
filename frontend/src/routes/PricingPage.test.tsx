import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../test/renderWithProviders";
import { PricingPage } from "./PricingPage";

describe("PricingPage", () => {
  it("shows a return link when opened from an in-flight job", () => {
    renderWithProviders(<PricingPage />, {
      initialEntries: ["/pricing?returnTo=%2Fjobs%2Fjob-1%3Faccess_token%3Dtoken%26tab%3Dpreview"],
    });

    expect(screen.getByRole("link", { name: /back to current job/i })).toHaveAttribute(
      "href",
      "/jobs/job-1?access_token=token&tab=preview",
    );
  });
});
