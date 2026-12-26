// Module M4 – Web interface: my projects – owner: Muhammad Hammad – implements FR-UI-02 (UC-02)
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Card, Loading, StageBadge } from "../components/ui.jsx";
import { useLoad } from "../hooks.js";
import { toDate } from "../stages.js";

const newProject = (
  <Link to="/projects/new" className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">
    New project
  </Link>
);

export default function Dashboard() {
  const { data: projects, error, loading, reload } = useLoad(() => api("GET", "/projects"), [], 5000);
  return (
    <Card title="My projects" actions={newProject}>
      <Alert error={error} onRetry={reload} />
      {loading && <Loading />}
      {projects?.length === 0 && (
        <p className="py-8 text-center text-sm text-slate-500">You have no projects yet. Click "New project" to start.</p>
      )}
      {projects?.length > 0 && (
        <ul className="divide-y divide-slate-200">
          {projects.map((p) => (
            <li key={p.project_id}>
              <Link to={`/projects/${p.project_id}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg px-2 py-3 hover:bg-slate-50">
                <span className="min-w-0">
                  <span className="block truncate font-medium text-slate-800">{p.title}</span>
                  <span className="text-xs text-slate-500">
                    {p.app_type} · {toDate(p.created_at).toLocaleString()}
                  </span>
                </span>
                <StageBadge stage={p.status} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
