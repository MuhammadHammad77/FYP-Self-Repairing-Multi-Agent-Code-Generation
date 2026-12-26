// Module M4 – Web interface: new project – owner: Muhammad Hammad – implements FR-UI-02 (UC-02 steps 1 and 2)
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Button, Card, Field } from "../components/ui.jsx";
import { useAction } from "../hooks.js";

const MAX = 5000;

export default function NewProject() {
  const navigate = useNavigate();
  const { health } = useOutletContext();
  const [form, setForm] = useState({ app_type: "BOOKING", title: "", client_request: "" });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const length = form.client_request.trim().length;
  const { run, busy, error } = useAction(async () => {
    const project = await api("POST", "/projects", { ...form, title: form.title.trim() || null });
    navigate(`/projects/${project.project_id}`);
  });

  return (
    <Card title="New project">
      <form className="space-y-4" onSubmit={(e) => (e.preventDefault(), run())}>
        {health?.llm_mode === "fake" && (
          <Alert tone="amber">
            Fake LLM mode is on: the agents answer with the recorded clinic example, whatever you write here.
          </Alert>
        )}
        <Field label="Application type" as="select" value={form.app_type} onChange={set("app_type")}>
          <option value="BOOKING">Booking</option>
        </Field>
        <Field label="Title (optional)" maxLength={120} value={form.title} onChange={set("title")} />
        <Field
          label="Describe the application you want" as="textarea" rows={8} value={form.client_request} onChange={set("client_request")}
          placeholder="Example: A small clinic wants patients to book appointments with a doctor; the receptionist can cancel or reschedule."
          hint={`${length} of ${MAX} characters. Write who uses the application and what they can do.`}
        />
        {length > MAX && <Alert>The description is too long. Please use at most {MAX} characters.</Alert>}
        <Alert error={error} />
        <Button type="submit" busy={busy} disabled={length === 0 || length > MAX}>
          Start project
        </Button>
      </form>
    </Card>
  );
}
