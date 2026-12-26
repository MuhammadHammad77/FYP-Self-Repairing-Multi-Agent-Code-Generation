// Module M4 – Web interface: registration page – owner: Muhammad Hammad – implements FR-UI-01 (UC-01)
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../auth.jsx";
import { Alert, Button, Card, Field } from "../components/ui.jsx";
import { useAction } from "../hooks.js";

export default function Register() {
  const { register } = useAuth();
  const location = useLocation();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const { run, busy, error } = useAction(() => register(form.name, form.email, form.password));
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  return (
    <div className="mx-auto max-w-md">
      <Card title="Create an account">
        <form className="space-y-4" onSubmit={(e) => (e.preventDefault(), run())}>
          <Field label="Name" autoComplete="name" required maxLength={100} value={form.name} onChange={set("name")} />
          <Field label="E-mail" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
          <Field
            label="Password" type="password" autoComplete="new-password" required minLength={8} maxLength={72}
            hint="At least 8 characters." value={form.password} onChange={set("password")}
          />
          <Alert error={error} />
          <Button type="submit" busy={busy} className="w-full">
            Register
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-600">
          Already registered?{" "}
          <Link to="/login" state={location.state} className="font-medium text-indigo-700 underline">
            Log in
          </Link>
        </p>
      </Card>
    </div>
  );
}
