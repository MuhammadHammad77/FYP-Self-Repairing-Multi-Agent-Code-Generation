// Module M4 – Web interface: clarification questions – owner: Muhammad Hammad – implements FR-UI-02 (UC-03)
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Badge, Button, Card, Loading, inputClass } from "../components/ui.jsx";
import { useAction, useLoad } from "../hooks.js";

const OTHER = "__other__";
const answerOf = (draft) => (draft?.choice === OTHER ? (draft.text ?? "").trim() : (draft?.choice ?? ""));

function Question({ q, draft = {}, onChange }) {
  return (
    <fieldset className="rounded-lg border border-slate-200 p-4">
      <legend className="px-1 text-sm font-semibold text-slate-800">
        {q.code}: {q.question}
      </legend>
      <div className="space-y-2">
        {[...q.options, OTHER].map((option) => (
          <label key={option} className="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
            <input
              type="radio" name={q.escalation_id} className="mt-0.5 accent-indigo-600"
              checked={draft.choice === option} onChange={() => onChange({ ...draft, choice: option })}
            />
            {option === OTHER ? "Another answer" : option}
          </label>
        ))}
        {draft.choice === OTHER && (
          <textarea
            aria-label={`Your answer for ${q.code}`} rows={2} maxLength={500} className={inputClass}
            value={draft.text ?? ""} onChange={(e) => onChange({ ...draft, text: e.target.value })}
          />
        )}
      </div>
    </fieldset>
  );
}

export default function Questions() {
  const { base, status, reloadProgress } = useOutletContext();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useLoad(() => api("GET", `${base}/escalations`), [base, status]);
  const [drafts, setDrafts] = useState({});

  const open = status === "AwaitingEscalationAnswer" ? (data ?? []).filter((q) => q.answer === null) : [];
  const answered = (data ?? []).filter((q) => q.answer !== null);
  const complete = open.length > 0 && open.every((q) => answerOf(drafts[q.escalation_id]));

  const submit = useAction(async () => {
    try {
      for (const q of open) {
        await api("POST", `${base}/escalations/${q.escalation_id}/answer`, { answer: answerOf(drafts[q.escalation_id]) });
      }
    } catch (e) {
      await reload(); // some answers may already be stored
      throw e;
    }
    await reloadProgress();
    navigate(base);
  });

  if (loading) return <Loading />;
  return (
    <div className="space-y-4">
      <Alert error={error} onRetry={reload} />
      {open.length > 0 && (
        <Card title={`Questions, round ${open[0].round} of 2`}>
          <p className="mb-4 text-sm text-slate-600">
            The interpretations of your request do not agree about these requirements. Please choose what you want.
          </p>
          <div className="space-y-4">
            {open.map((q) => (
              <Question
                key={q.escalation_id} q={q} draft={drafts[q.escalation_id]}
                onChange={(d) => setDrafts((all) => ({ ...all, [q.escalation_id]: d }))}
              />
            ))}
            <Alert error={submit.error} />
            <Button onClick={submit.run} busy={submit.busy} disabled={!complete}>
              Send answers
            </Button>
            {!complete && <p className="text-xs text-slate-500">Please answer every question.</p>}
          </div>
        </Card>
      )}
      {open.length === 0 && !error && (
        <Card title="Questions">
          <p className="text-sm text-slate-600">
            {status === "Submitted" || status === "ExtractingRequirements"
              ? "The Requirements Agent is working. Questions appear here if something is not clear."
              : "There are no open questions."}
          </p>
        </Card>
      )}
      {answered.length > 0 && (
        <Card title="Your answers">
          <ul className="space-y-3">
            {answered.map((q) => (
              <li key={q.escalation_id} className="text-sm">
                <span className="text-slate-500">
                  <Badge>Round {q.round}</Badge> {q.code}: {q.question}
                </span>
                <span className="mt-1 block break-words font-medium text-slate-800">{q.answer}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
