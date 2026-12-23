import { useEffect, useState } from "react";
import { api, type Portfolio } from "../api/client";
import { formatUsd } from "../format";

type LoadState =
  | { kind: "loading" }
  | { kind: "empty" }
  | { kind: "error"; message: string }
  | { kind: "ready"; portfolio: Portfolio };

export function Dashboard() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const list = await api.listPortfolios();
        const main = list.find((p) => p.kind === "main");
        if (!main) {
          if (!cancelled) setState({ kind: "empty" });
          return;
        }
        const portfolio = await api.getPortfolio(main.id);
        if (!cancelled) setState({ kind: "ready", portfolio });
      } catch (e) {
        if (!cancelled)
          setState({ kind: "error", message: e instanceof Error ? e.message : String(e) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "loading") return <p role="status">Loading…</p>;

  if (state.kind === "error")
    return (
      <div role="alert" className="panel error">
        <h2>Could not reach the backend</h2>
        <p>{state.message}</p>
      </div>
    );

  if (state.kind === "empty")
    return (
      <div className="panel">
        <h2>No main portfolio yet</h2>
        <p>
          Creating a portfolio from the UI arrives in a later milestone. For now, create one via
          the API, then reload.
        </p>
      </div>
    );

  const p = state.portfolio;
  return (
    <section className="panel" aria-labelledby="pf-heading">
      <h2 id="pf-heading">{p.name}</h2>
      <p className="meta">
        <span className="pill">{p.mode} mode</span>{" "}
        <span>as of {p.as_of}</span>
      </p>
      <dl className="totals">
        <div>
          <dt>Net asset value</dt>
          <dd data-testid="nav">{formatUsd(p.nav)}</dd>
        </div>
        <div>
          <dt>Cash</dt>
          <dd data-testid="cash">{formatUsd(p.cash)}</dd>
        </div>
      </dl>

      <h3>Holdings</h3>
      <table>
        <thead>
          <tr>
            <th scope="col">Symbol</th>
            <th scope="col">Shares</th>
            <th scope="col">Close</th>
            <th scope="col">Market value</th>
          </tr>
        </thead>
        <tbody>
          {p.holdings.map((h) => (
            <tr key={h.symbol}>
              <td>{h.symbol}</td>
              <td>{h.quantity}</td>
              <td>{formatUsd(h.close)}</td>
              <td>{formatUsd(h.market_value)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="caveat">
        Prices are simulated, price-only (no dividends or splits). Not an executable market price
        or a recommendation.
      </p>
    </section>
  );
}
