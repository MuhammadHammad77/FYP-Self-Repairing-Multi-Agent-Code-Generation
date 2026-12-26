// Module M4 – Web interface: requirement list – owner: Muhammad Hammad – implements FR-UI-03, FR-RQ-06 (UC-04)
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Badge, Button, Card, ConfidenceBar, Loading, inputClass } from "../components/ui.jsx";
import { useAction, useLoad } from "../hooks.js";

const STATUS_TONE = { EXTRACTED: "slate", ESCALATED: "amber", ASSUMED: "amber", CONFIRMED: "green" };
const MIN = 3;

function Row({ req, threshold, editable, base, onChanged }) {
  const [mode, setMode] = useState("view"); // view, edit or delete
  const [text, setText] = useState(req.text);
  const path = `${base}/requirements/${req.req_id}`;
  const save = useAction(async () => {
    await api("PUT", path, { text });
    await onChanged();
    setMode("view");
  });
  const remove = useAction(async () => {
    await api("DELETE", path);
    await onChanged();
  });
  const assumed = req.status === "ASSUMED";

  return (
    <li className={`rounded-lg border p-4 ${assumed ? "border-amber-300 bg-amber-50" : "border-slate-200"}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-slate-800">{req.code}</span>
          <Badge>{req.category}</Badge>
          <Badge tone={STATUS_TONE[req.status]}>{req.status}</Badge>
        </span>
        <ConfidenceBar value={req.confidence} threshold={threshold} />
      </div>
      {mode === "edit" ? (
        <textarea aria-label={`Text of ${req.code}`} rows={2} maxLength={500} className={`mt-3 ${inputClass}`} value={text} onChange={(e) => setText(e.target.value)} />
      ) : (
        <p className="mt-2 break-words text-sm text-slate-800">{req.text}</p>
      )}
      {assumed && <p className="mt-1 text-xs text-amber-800">Assumed: this was still not clear, so the most common reading is used. Please check it.</p>}
      <div className="mt-2">
        <Alert error={save.error ?? remove.error} />
      </div>
      {editable && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {mode === "view" && (
            <>
              <Button kind="secondary" aria-label={`Edit ${req.code}`} onClick={() => (setText(req.text), setMode("edit"))}>Edit</Button>
              <Button kind="danger" aria-label={`Delete ${req.code}`} onClick={() => setMode("delete")}>Delete</Button>
            </>
          )}
          {mode === "edit" && (
            <>
              <Button onClick={save.run} busy={save.busy} disabled={text.trim().length < MIN}>Save</Button>
              <Button kind="secondary" onClick={() => setMode("view")}>Cancel</Button>
            </>
          )}
          {mode === "delete" && (
            <>
              <span className="text-sm text-slate-700">Delete {req.code}?</span>
              <Button kind="danger" onClick={remove.run} busy={remove.busy}>Yes, delete</Button>
              <Button kind="secondary" onClick={() => setMode("view")}>No</Button>
            </>
          )}
        </div>
      )}
    </li>
  );
}

function AddForm({ base, onChanged }) {
  const [text, setText] = useState("");
  const add = useAction(async () => {
    await api("POST", `${base}/requirements`, { text });
    await onChanged();
    setText("");
  });
  return (
    <form className="mt-4 space-y-2" onSubmit={(e) => (e.preventDefault(), add.run())}>
      <div className="flex flex-wrap gap-2">
        <input
          aria-label="New requirement" placeholder="Add a requirement, for example: The admin can add doctors."
          maxLength={500} className={`${inputClass} min-w-0 flex-1`} value={text} onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit" kind="secondary" busy={add.busy} disabled={text.trim().length < MIN}>Add</Button>
      </div>
      <Alert error={add.error} />
    </form>
  );
}

export default function Requirements() {
  const { base, status, reloadProgress } = useOutletContext();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useLoad(
    async () => {
      const [requirements, info] = await Promise.all([api("GET", `${base}/requirements`), api("GET", `${base}/interpretations`)]);
      return { requirements, threshold: info.threshold };
    },
    [base, status],
  );
  const confirm = useAction(async () => {
    await api("POST", `${base}/requirements/confirm`);
    await reloadProgress();
    navigate(base);
  });

  if (loading) return <Loading />;
  if (!data) return <Alert error={error} onRetry={reload} />;
  const editable = status === "AwaitingConfirmation";
  const { requirements, threshold } = data;
  return (
    <Card title="Requirements">
      <Alert error={error} onRetry={reload} />
      {requirements.length === 0 && !editable && (
        <p className="text-sm text-slate-600">The requirements appear here when the Requirements Agent is ready.</p>
      )}
      <ul className="space-y-3">
        {requirements.map((r) => (
          <Row key={r.req_id} req={r} threshold={threshold} editable={editable} base={base} onChanged={reload} />
        ))}
      </ul>
      {editable && (
        <>
          <AddForm base={base} onChanged={reload} />
          <div className="mt-6 space-y-2 border-t border-slate-200 pt-4">
            {requirements.length === 0 && <Alert tone="amber">Please add at least one requirement. Then you can confirm.</Alert>}
            <Alert error={confirm.error} />
            <Button onClick={confirm.run} busy={confirm.busy} disabled={requirements.length === 0}>Confirm requirements</Button>
            <p className="text-xs text-slate-500">After you confirm, the list cannot be changed.</p>
          </div>
        </>
      )}
      {status === "AwaitingEscalationAnswer" && (
        <p className="mt-4 text-sm text-slate-600">You can edit the list after you have answered the questions.</p>
      )}
    </Card>
  );
}
