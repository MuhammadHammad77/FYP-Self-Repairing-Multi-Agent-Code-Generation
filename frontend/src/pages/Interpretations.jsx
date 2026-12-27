// Module M4 – Web interface: interpretations – owner: Muhammad Hammad – implements FR-UI-03 (shows FR-RQ-02, decision D5)
import { useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Card, ConfidenceBar, Loading } from "../components/ui.jsx";
import { useLoad } from "../hooks.js";

function Round({ round, items, threshold }) {
  const rows = items[0].scores.map((first, i) => {
    const scores = items.map((item) => item.scores[i]);
    return { code: first.code, text: first.text, scores, confidence: scores.filter((s) => s.match).length / scores.length };
  });
  return (
    <Card title={round === 0 ? "First reading of the request" : `After the answers of round ${round}`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[42rem] text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className="py-2 pr-3 font-medium">Requirement (reference list)</th>
              {items.map((item) => (
                <th key={item.sample_no} className="px-2 py-2 text-center font-medium">No. {item.sample_no}</th>
              ))}
              <th className="py-2 pl-3 font-medium">Confidence</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {rows.map((row) => (
              <tr key={row.code}>
                <th scope="row" className="py-2 pr-3 font-normal text-slate-800">
                  <span className="font-semibold">{row.code}</span> {row.text}
                </th>
                {row.scores.map((s, i) => (
                  <td key={i} title={s.best_text ? `Closest: ${s.best_text}` : "Not in this interpretation"} className={`px-2 py-2 text-center ${s.match ? "text-emerald-700" : "text-red-700"}`}>
                    <span className="block whitespace-nowrap font-semibold">{s.match ? "✓ same" : "✗ no"}</span>
                    <span className="text-xs">{s.similarity.toFixed(2)}</span>
                  </td>
                ))}
                <td className="py-2 pl-3"><ConfidenceBar value={row.confidence} threshold={threshold} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        {items.map((item) => (
          <details key={item.sample_no} className="rounded-lg border border-slate-200 p-3 text-sm">
            <summary className="cursor-pointer font-medium text-slate-700">Interpretation {item.sample_no}</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-700">
              {item.requirements.map((r, i) => (
                <li key={i}>{r.text}</li>
              ))}
            </ul>
          </details>
        ))}
      </div>
    </Card>
  );
}

export default function Interpretations() {
  const { base, status } = useOutletContext();
  const { data, error, loading, reload } = useLoad(() => api("GET", `${base}/interpretations`), [base, status]);
  if (loading) return <Loading />;
  if (!data) return <Alert error={error} onRetry={reload} />;
  const rounds = Object.entries(Object.groupBy(data.interpretations, (i) => i.round));
  return (
    <div className="space-y-4">
      <Alert error={error} onRetry={reload} />
      <p className="text-sm text-slate-600">
        The system reads the request {data.interpretations.length > 0 ? rounds[0][1].length : "several"} more times. Confidence is
        the part of these interpretations that contain the same requirement. Two sentences count as the same from a similarity of{" "}
        {data.similarity_threshold}, if they contain the same numbers. Below {Math.round(data.threshold * 100)}% confidence the system asks you.
      </p>
      {rounds.length === 0 && (
        <Card title="Interpretations">
          <p className="text-sm text-slate-600">The interpretations appear here when the Requirements Agent is ready.</p>
        </Card>
      )}
      {rounds.map(([round, items]) => (
        <Round key={round} round={Number(round)} items={items} threshold={data.threshold} />
      ))}
    </div>
  );
}
