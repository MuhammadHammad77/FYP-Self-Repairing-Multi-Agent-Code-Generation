// Module M4 – Web interface: page frame – owner: Muhammad Hammad
import { Link, Outlet } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { useLoad } from "../hooks.js";
import { Badge, Button } from "./ui.jsx";

export default function Layout() {
  const { user, logout } = useAuth();
  const { data: health } = useLoad(() => api("GET", "/health"));
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link to="/" className="font-semibold text-slate-800">
            Self-Repairing Code Generation
          </Link>
          <div className="flex items-center gap-3 text-sm text-slate-600">
            {health?.llm_mode === "fake" && <Badge tone="amber">Fake LLM mode</Badge>}
            {user && (
              <>
                <span>{user.name}</span>
                <Button kind="secondary" onClick={logout}>
                  Log out
                </Button>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Outlet context={{ health }} />
      </main>
    </div>
  );
}
