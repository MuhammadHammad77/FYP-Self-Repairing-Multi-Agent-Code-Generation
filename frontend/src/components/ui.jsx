// Module M4 – Web interface: small shared components – owner: Muhammad Hammad
import { Component, useId } from "react";
import { percent, stageInfo } from "../stages.js";

const BUTTONS = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700",
  secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
  danger: "border border-red-300 bg-white text-red-700 hover:bg-red-50",
};

export function Button({ kind = "primary", busy = false, disabled, children, className = "", ...rest }) {
  return (
    <button
      type="button"
      disabled={disabled || busy}
      className={`rounded-lg px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50 ${BUTTONS[kind]} ${className}`}
      {...rest}
    >
      {busy ? "Please wait..." : children}
    </button>
  );
}

export const inputClass =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-2 focus:outline-indigo-200";

export function Field({ label, hint, as: Tag = "input", ...rest }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {label}
      </label>
      <Tag id={id} className={inputClass} {...rest} />
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Card({ title, actions, children }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-lg font-semibold text-slate-800">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

const TONES = {
  blue: "border-blue-200 bg-blue-50 text-blue-800",
  amber: "border-amber-300 bg-amber-50 text-amber-900",
  green: "border-emerald-200 bg-emerald-50 text-emerald-800",
  red: "border-red-200 bg-red-50 text-red-800",
  slate: "border-slate-200 bg-slate-100 text-slate-700",
};

export function Alert({ error, tone = "red", children, onRetry }) {
  if (!error && !children) return null;
  return (
    <div role={tone === "red" ? "alert" : "status"} className={`rounded-lg border px-4 py-3 text-sm ${TONES[tone]}`}>
      {error ? error.message : children}
      {onRetry && (
        <button type="button" onClick={onRetry} className="ml-3 font-medium underline">
          Try again
        </button>
      )}
    </div>
  );
}

export function Badge({ tone = "slate", children }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export const StageBadge = ({ stage }) => <Badge tone={stageInfo(stage).tone}>{stage}</Badge>;

export function Loading({ text = "Loading..." }) {
  return (
    <p role="status" className="p-8 text-center text-sm text-slate-500">
      {text}
    </p>
  );
}

export function ConfidenceBar({ value, threshold }) {
  const low = value < threshold;
  return (
    <div className="flex items-center gap-2">
      <div
        role="meter"
        aria-label="Confidence"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(value * 100)}
        className="relative h-2 w-28 rounded-full bg-slate-200"
      >
        <div className={`h-2 rounded-full ${low ? "bg-amber-500" : "bg-emerald-500"}`} style={{ width: percent(value) }} />
        <div className="absolute -top-0.5 h-3 w-px bg-slate-500" style={{ left: percent(threshold) }} title={`Threshold ${percent(threshold)}`} />
      </div>
      <span className={`w-10 text-xs font-medium ${low ? "text-amber-700" : "text-slate-600"}`}>{percent(value)}</span>
    </div>
  );
}

// Shows a message instead of a blank page if a component crashes.
export class ErrorBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="mx-auto max-w-lg p-8">
        <Alert>
          Something went wrong on this page.{" "}
          <a href="/" className="font-medium underline">
            Go to my projects
          </a>
        </Alert>
      </div>
    );
  }
}
