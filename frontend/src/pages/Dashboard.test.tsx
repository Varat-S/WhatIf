import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Dashboard } from "./Dashboard";
import type { Portfolio, PortfolioSummary } from "../api/client";

const summary: PortfolioSummary[] = [{ id: 1, name: "Main", kind: "main", mode: "demo" }];

// The mandatory numeric fixture at T0: NAV must display as $10,000.00.
const fixture: Portfolio = {
  id: 1,
  name: "Main",
  kind: "main",
  mode: "demo",
  seed_date: "2024-01-02",
  as_of: "2024-01-02",
  cash: "4800.000000",
  nav: "10000.000000",
  holdings: [
    { symbol: "AAPL.US", quantity: 10, close: "200.000000", market_value: "2000.000000" },
    { symbol: "MSFT.US", quantity: 5, close: "400.000000", market_value: "2000.000000" },
    { symbol: "NVDA.US", quantity: 10, close: "120.000000", market_value: "1200.000000" },
  ],
};

function mockFetch(routes: Record<string, unknown>) {
  return vi.fn(async (url: string) => {
    const path = url.replace("/api", "");
    const body = routes[path];
    if (body === undefined) {
      return { ok: false, status: 404, text: async () => "not found" } as Response;
    }
    return { ok: true, status: 200, json: async () => body } as Response;
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Dashboard", () => {
  it("renders the fixture NAV and holdings", async () => {
    vi.stubGlobal(
      "fetch",
      mockFetch({ "/portfolios": summary, "/portfolios/1": fixture }),
    );

    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByTestId("nav")).toHaveTextContent("$10,000.00");
    });
    expect(screen.getByTestId("cash")).toHaveTextContent("$4,800.00");
    expect(screen.getByText("AAPL.US")).toBeInTheDocument();
    expect(screen.getByText(/price-only/i)).toBeInTheDocument();
  });

  it("shows an empty state when no main portfolio exists", async () => {
    vi.stubGlobal("fetch", mockFetch({ "/portfolios": [] }));
    render(<Dashboard />);
    await waitFor(() => {
      expect(screen.getByText(/No main portfolio yet/i)).toBeInTheDocument();
    });
  });

  it("shows an error state when the backend is unreachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("network down");
      }),
    );
    render(<Dashboard />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/network down/i);
    });
  });
});
