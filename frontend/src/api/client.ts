// Typed API client. Types mirror the backend's Pydantic response models.
// Money fields are strings on the wire (exact decimals), never JS numbers.

export interface Holding {
  symbol: string;
  quantity: number;
  close: string;
  market_value: string;
}

export interface Portfolio {
  id: number;
  name: string;
  kind: string;
  mode: string;
  seed_date: string;
  as_of: string;
  cash: string;
  nav: string;
  holdings: Holding[];
}

export interface PortfolioSummary {
  id: number;
  name: string;
  kind: string;
  mode: string;
}

export interface Health {
  status: string;
  mode: string;
}

// In dev, Vite proxies "/api/*" to the backend. In the built container the
// frontend is served behind the same origin, so a relative base works.
const BASE = "/api";

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`GET ${path} failed (${res.status}): ${body}`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => getJson<Health>("/health"),
  listPortfolios: () => getJson<PortfolioSummary[]>("/portfolios"),
  getPortfolio: (id: number) => getJson<Portfolio>(`/portfolios/${id}`),
};
