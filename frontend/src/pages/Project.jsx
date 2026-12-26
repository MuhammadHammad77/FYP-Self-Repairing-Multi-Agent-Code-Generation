// Module M4 – Web interface: project frame – owner: Muhammad Hammad – implements FR-UI-04 (UC-07)
// Loads the progress every 2 seconds and shows the client's next step. The tabs are the pages below it.
import { Link, NavLink, Outlet, useLocation, useParams } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Loading, StageBadge } from "../components/ui.jsx";
import { useLoad } from "../hooks.js";
import { FINAL_STAGES } from "../stages.js";

const TABS = [
  ["", "Progress"],
  ["questions", "Questions"],
  ["requirements", "Requirements"],
  ["interpretations", "Interpretations"],
  ["results", "Result"],
];

// stage -> page, text, link text, color
const NEXT_STEP = {
  AwaitingEscalationAnswer: ["questions", "Some requirements are not clear.", "Answer the questions"],
  AwaitingConfirmation: ["requirements", "The requirement list is ready.", "Check and confirm it"],
  BundleReady: ["results", "The code is written and all tests pass.", "See the result", "green"],
  RepairEscalated: ["results", "The code still fails after all repair cycles.", "See what works"],
};

export default function Project() {
  const { projectId } = useParams();
  const { pathname } = useLocation();
  const base = `/projects/${projectId}`;
  const project = useLoad(() => api("GET", base), [base]);
  const progress = useLoad(() => api("GET", `${base}/progress`), [base], 2000);

  if (project.error && !project.data) {
    if ([404, 422].includes(project.error.status)) return <Alert>Project not found.</Alert>; // 422: the id in the address is not valid
    return <Alert error={project.error} onRetry={project.reload} />;
  }
  if (!project.data || (!progress.data && !progress.error)) return <Loading />;

  const status = progress.data?.status ?? project.data.status;
  const [page, text, action, tone = "amber"] = NEXT_STEP[status] ?? [];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="min-w-0 break-words text-xl font-semibold text-slate-800">{project.data.title}</h1>
        <StageBadge stage={status} />
      </div>
      <nav aria-label="Project pages" className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([path, label]) => (
          <NavLink
            key={label}
            to={path ? `${base}/${path}` : base}
            end={!path}
            className={({ isActive }) =>
              `whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium ${isActive ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-600 hover:text-slate-900"}`
            }
          >
            {label}
          </NavLink>
        ))}
      </nav>
      <Alert error={progress.error} />
      {progress.data?.error && !progress.error && <Alert>The pipeline stopped: {progress.data.error}</Alert>}
      {page && !pathname.endsWith(`/${page}`) && (
        <Alert tone={tone}>
          {text}{" "}
          <Link to={`${base}/${page}`} className="font-medium underline">
            {action}
          </Link>
        </Alert>
      )}
      <Outlet
        context={{
          base, status, project: project.data, progress: progress.data, reloadProgress: progress.reload,
          finished: FINAL_STAGES.includes(status),
        }}
      />
    </div>
  );
}
