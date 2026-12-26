// Module M4 – Web interface: login page – owner: Muhammad Hammad – implements FR-UI-01 (UC-01)
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../auth.jsx";
import { Alert, Button, Card, Field } from "../components/ui.jsx";
import { useAction } from "../hooks.js";

export default function Login() {
  const { login, notice } = useAuth();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const { run, busy, error } = useAction(() => login(form.email, form.password));
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  return (
    <div className="mx-auto max-w-md">
      <Card title="Log in">
        <form className="space-y-4" onSubmit={(e) => (e.preventDefault(), run())}>
          {notice && !error && <Alert tone="amber">{notice}</Alert>}
          <Field label="E-mail" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
          <Field label="Password" type="password" autoComplete="current-password" required value={form.password} onChange={set("password")} />
          <Alert error={error} />
          <Button type="submit" busy={busy} className="w-full">
            Log in
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-600">
          No account?{" "}
          <Link to="/register" state={location.state} className="font-medium text-indigo-700 underline">
            Register
          </Link>
        </p>
      </Card>
    </div>
  );
}
