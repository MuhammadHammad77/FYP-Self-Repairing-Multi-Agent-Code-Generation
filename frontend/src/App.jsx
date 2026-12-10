import { useEffect, useState } from "react";

// Phase 1 hello page: shows whether the backend answers on /api/health.
export default function App() {
  const [health, setHealth] = useState({ state: "loading" });

  useEffect(() => {
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data) => setHealth({ state: "ok", data }))
      .catch((err) => setHealth({ state: "error", message: err.message }));
  }, []);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <div className="max-w-xl w-full rounded-2xl bg-white shadow p-8">
        <h1 className="text-2xl font-semibold text-slate-800">
          Self-Repairing Multi-Agent Code Generation
        </h1>
        <p className="mt-2 text-slate-500">
          CRUD web applications with confidence-based human escalation.
        </p>
        <div className="mt-6 rounded-lg border p-4 text-sm">
          {health.state === "loading" && <span className="text-slate-500">Checking backend...</span>}
          {health.state === "ok" && (
            <span className="text-emerald-700">
              Backend is running (version {health.data.version}, LLM mode: {health.data.llm_mode}).
            </span>
          )}
          {health.state === "error" && (
            <span className="text-red-700">
              Backend is not reachable ({health.message}). Start it with scripts\start_all.ps1.
            </span>
          )}
        </div>
      </div>
    </main>
  );
}
