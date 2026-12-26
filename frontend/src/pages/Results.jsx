// Module M4 – Web interface: result page – owner: Muhammad Hammad – implements FR-UI-04 (UC-05 results, UC-07)
// Shows what is really stored: coverage per requirement, test runs, repairs, scans and code files with versions.
import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Badge, Card, Loading, inputClass } from "../components/ui.jsx";
import { useLoad } from "../hooks.js";

const COVERAGE_TONE = { covered: "green", "partially covered": "amber", failing: "red", uncovered: "slate" };
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function Coverage({ requirements, tests, lastRun }) {
  const outcome = Object.fromEntries((lastRun?.results ?? []).map((r) => [r.name, r]));
  return (
    <Card title="Tests per requirement">
      <ul className="divide-y divide-slate-200">
        {requirements.map((r) => (
          <li key={r.code} className="py-3 text-sm">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="min-w-0 flex-1 break-words text-slate-800">
                <span className="font-semibold">{r.code}</span> {r.text}
              </p>
              <Badge tone={COVERAGE_TONE[r.coverage]}>{r.coverage ?? "not tested yet"}</Badge>
            </div>
            {tests.filter((t) => t.req === r.code).map((t) => {
              const status = outcome[t.name]?.status;
              return (
                <details key={t.name} className="mt-2 rounded-lg border border-slate-200 px-3 py-2">
                  <summary className="cursor-pointer break-words text-slate-700">
                    <span className={status === "passed" ? "text-emerald-700" : status ? "text-red-700" : "text-slate-500"}>
                      {status === "passed" ? "✓ passed" : status ? `✗ ${status}` : "not run yet"}
                    </span>{" "}
                    {t.name}
                  </summary>
                  <Code text={t.code} />
                </details>
              );
            })}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Code({ text }) {
  return (
    <pre tabIndex={0} className="mt-2 max-h-96 overflow-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
      <code>{text}</code>
    </pre>
  );
}

function Runs({ runs }) {
  return (
    <Card title="Test runs in the sandbox">
      {runs.length === 0 && <p className="text-sm text-slate-600">No test run yet.</p>}
      <ol className="space-y-3">
        {runs.map((run) => {
          const failed = run.results.filter((r) => r.status !== "passed");
          return (
            <li key={run.cycle} className="rounded-lg border border-slate-200 p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-800">Run {run.cycle + 1}</span>
                <span className="text-slate-500">{run.cycle === 0 ? "first code" : `after repair ${run.cycle}`}</span>
                <Badge tone={run.failed || run.exit_code ? "red" : "green"}>
                  {run.passed} passed, {run.failed} failed
                </Badge>
                {run.failure_class && <Badge tone="amber">{run.failure_class}</Badge>}
                <span className="text-xs text-slate-500">{run.duration_s.toFixed(1)} s</span>
              </div>
              {failed.map((r) => (
                <details key={r.name} className="mt-2">
                  <summary className="cursor-pointer break-words text-red-700">{r.req}: {r.name}</summary>
                  <Code text={r.message ?? ""} />
                </details>
              ))}
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function Repairs({ repairs, max }) {
  return (
    <Card title={`Repair cycles (${repairs.length} of at most ${max})`}>
      {repairs.length === 0 && <p className="text-sm text-slate-600">No repair until now.</p>}
      <ol className="space-y-3">
        {repairs.map((r) => (
          <li key={r.cycle} className="rounded-lg border border-slate-200 p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-800">Repair {r.cycle}</span>
              <Badge tone="amber">{r.failure_class}</Badge>
              <Badge tone={r.resolved ? "green" : "slate"}>{r.resolved ? "solved" : "not solved"}</Badge>
            </div>
            <p className="mt-1 break-words text-slate-600">
              {r.changed_files.length ? `Changed: ${r.changed_files.join(", ")}` : "No file changed yet."}
            </p>
            {r.error_summary && (
              <details className="mt-2">
                <summary className="cursor-pointer text-slate-700">Problem</summary>
                <Code text={r.error_summary} />
              </details>
            )}
          </li>
        ))}
      </ol>
    </Card>
  );
}

function Scans({ scans }) {
  return (
    <Card title="Security scans (Bandit)">
      {scans.length === 0 && <p className="text-sm text-slate-600">No scan yet.</p>}
      <ol className="space-y-3">
        {scans.map((scan) => (
          <li key={scan.cycle} className="text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-800">Scan {scan.cycle + 1}</span>
              <Badge tone={scan.blocked ? "red" : "green"}>{scan.blocked ? "blocked" : "not blocked"}</Badge>
              <span className="text-slate-500">{plural(scan.findings.length, "finding")}</span>
            </div>
            <ul className="mt-1 space-y-1">
              {scan.findings.map((f, i) => (
                <li key={i} className="break-words text-slate-700">
                  {f.test_id} ({f.severity} severity, {f.confidence} confidence) {f.path}, line {f.line}: {f.message}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function Files({ files }) {
  const mostChanged = files.reduce((a, b) => (b.versions.length > a.versions.length ? b : a));
  const [path, setPath] = useState(null);
  const [version, setVersion] = useState(null); // null: the newest one
  const file = files.find((f) => f.path === path) ?? mostChanged;
  const shown = file.versions.find((v) => v.version === version) ?? file.versions.at(-1);
  const label = (v) => (v.version === 0 ? "0 (skeleton)" : v.repair_cycle ? `${v.version} (repair ${v.repair_cycle})` : `${v.version} (first code)`);
  return (
    <Card title="Code files">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-sm font-medium text-slate-700 sm:col-span-2">
          File
          <select className={`mt-1 ${inputClass}`} value={file.path} onChange={(e) => { setPath(e.target.value); setVersion(null); }}>
            {files.map((f) => <option key={f.path}>{f.path}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          Version
          <select className={`mt-1 ${inputClass}`} value={shown.version} onChange={(e) => setVersion(Number(e.target.value))}>
            {file.versions.map((v) => <option key={v.version} value={v.version}>{label(v)}</option>)}
          </select>
        </label>
      </div>
      <Code text={shown.content} />
    </Card>
  );
}

export default function Results() {
  const { base, status, progress } = useOutletContext();
  // The log grows with every step, so new results appear without a reload of the page.
  const { data, error, loading, reload } = useLoad(() => api("GET", `${base}/results`), [base, status, progress?.log.length]);
  if (loading) return <Loading />;
  if (!data) return <Alert error={error} onRetry={reload} />;
  if (data.files.length === 0) {
    return (
      <Card title="Result">
        <p className="text-sm text-slate-600">The result appears here after you confirm the requirements.</p>
      </Card>
    );
  }
  const uncovered = data.requirements.filter((r) => r.coverage === "uncovered").map((r) => r.code);
  return (
    <div className="space-y-4">
      <Alert error={error} onRetry={reload} />
      {data.notice && (
        <Alert tone="amber">
          The code still fails after {plural(data.notice.cycles, "repair cycle")} ({data.notice.failure_class}). The list below shows
          which requirements work.
        </Alert>
      )}
      {uncovered.length > 0 && (
        <Alert tone="amber">No test was written for {uncovered.join(", ")}. Nobody has checked if this works.</Alert>
      )}
      <Coverage requirements={data.requirements} tests={data.tests} lastRun={data.runs.at(-1)} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Runs runs={data.runs} />
        <Repairs repairs={data.repairs} max={data.max_repair_cycles} />
      </div>
      <Scans scans={data.scans} />
      <Files files={data.files} />
    </div>
  );
}
