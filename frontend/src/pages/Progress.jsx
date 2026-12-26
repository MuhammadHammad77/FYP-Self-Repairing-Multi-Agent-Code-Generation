// Module M4 – Web interface: progress page – owner: Muhammad Hammad – implements FR-UI-04 (UC-07)
import { useOutletContext } from "react-router-dom";
import { Card, Loading } from "../components/ui.jsx";
import { STEPS, formatDuration, stageInfo, toDate } from "../stages.js";

function Steps({ status, log }) {
  const current = STEPS.indexOf(status);
  const repaired = log.some((entry) => entry.type === "RepairTask");
  const asked = log.some((entry) => entry.type === "ClarificationQuestion");
  return (
    <ol className="space-y-3">
      {STEPS.map((step, i) => {
        // The question and the repair step are skipped when they are not needed.
        const why =
          step === "AwaitingEscalationAnswer" && !asked ? "Not needed: every requirement was clear."
          : step === "Repairing" && !repaired ? "Not needed: the first code passed."
          : null;
        const skipped = why && current > i;
        const state = i === current ? "now" : skipped ? "skipped" : i < current ? "done" : "open";
        return (
          <li key={step} className="flex gap-3" aria-current={state === "now" ? "step" : undefined}>
            <span
              aria-hidden="true"
              className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs ${
                { now: "bg-indigo-600 text-white", done: "bg-emerald-500 text-white" }[state] ?? "border border-slate-300 text-slate-400"
              }`}
            >
              {{ now: step === "BundleReady" ? "✓" : "•", done: "✓", skipped: "–" }[state]}
            </span>
            <span className={state === "now" ? "text-slate-900" : "text-slate-500"}>
              <span className="text-sm font-medium">{step}</span>
              {state === "now" && <span className="block text-sm">{stageInfo(step).text}</span>}
              {state === "skipped" && <span className="block text-xs">{why}</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export default function Progress() {
  const { project, progress, status } = useOutletContext();
  if (!progress) return <Loading />;
  const facts = [
    ["Stage", status],
    ["Repair cycle", progress.repair_cycle],
    ["Time since start", formatDuration(progress.elapsed_s)],
    ["Tokens used", progress.tokens_used.toLocaleString()],
  ];
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {facts.map(([name, value]) => (
          <div key={name} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <dt className="text-xs text-slate-500">{name}</dt>
            <dd className="mt-1 break-words text-sm font-semibold text-slate-800">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Pipeline">
          {STEPS.includes(status) ? (
            <Steps status={status} log={progress.log} />
          ) : (
            <p className="text-sm text-slate-600">{stageInfo(status).text}</p>
          )}
        </Card>
        <div className="lg:col-span-2">
          <Card title="Agent log">
            {progress.log.length === 0 && <p className="text-sm text-slate-500">No messages yet.</p>}
            <ol className="space-y-3">
              {progress.log.map((entry, i) => (
                <li key={i} className="border-l-2 border-slate-200 pl-3 text-sm">
                  <span className="text-xs text-slate-500">
                    {toDate(entry.time).toLocaleTimeString()} · {entry.sender} → {entry.receiver}
                  </span>
                  <span className="block break-words text-slate-800">{entry.summary}</span>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
      <Card title="Client request">
        <p className="whitespace-pre-wrap break-words text-sm text-slate-700">{project.client_request}</p>
      </Card>
    </div>
  );
}
