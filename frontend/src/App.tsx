import { Dashboard } from "./pages/Dashboard";

export function App() {
  return (
    <main className="app">
      <header className="app-header">
        <h1>Forkfolio</h1>
        <p className="tagline">Simulated portfolio forking — educational, price-only.</p>
      </header>
      <Dashboard />
    </main>
  );
}
