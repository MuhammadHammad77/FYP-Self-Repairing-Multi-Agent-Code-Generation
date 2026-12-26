// Module M4 – Web interface: component tests – owner: Muhammad Hammad – FR-UI-01..04
// The whole app is rendered; only fetch() is replaced by a small fake backend.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";
import App from "../App.jsx";

const USER = { user_id: "u1", name: "Sara", email: "sara@example.com", role: "CLIENT" };
const PROJECT = {
  project_id: "p1", title: "Clinic", app_type: "BOOKING", client_request: "A small clinic", status: "Submitted",
  created_at: "2026-12-27T10:00:00",
};
const req = (n, extra = {}) => ({
  req_id: `r${n}`, code: `R${n}`, text: `Requirement number ${n}.`, category: "rule", confidence: 1, status: "EXTRACTED", ...extra,
});
const question = (n) => ({
  escalation_id: `e${n}`, code: `R${n}`, round: 1, question: `Question ${n}?`, options: [`Option A${n}`, `Option B${n}`], answer: null,
});

// routes: "METHOD /path" -> data, or [status, data], or a function(body) that returns one of these
function backend(routes) {
  const calls = [];
  const all = { "GET /health": { status: "ok", llm_mode: "fake" }, "GET /auth/me": USER, "GET /projects/p1": PROJECT, ...routes };
  vi.stubGlobal("fetch", vi.fn(async (url, { method, body }) => {
    const key = `${method} ${url.replace("/api", "")}`;
    const data = body ? JSON.parse(body) : undefined;
    calls.push([key, data]);
    let answer = all[key];
    if (typeof answer === "function") answer = answer(data);
    if (answer === undefined) answer = [404, { detail: `No route ${key}` }];
    const [status, json] = Array.isArray(answer) && typeof answer[0] === "number" ? answer : [200, answer];
    return { ok: status < 400, status, json: async () => (json === undefined ? JSON.parse("") : json) };
  }));
  return { calls, all, sent: (key) => calls.filter(([k]) => k === key).map(([, d]) => d) };
}

function open(path, { loggedIn = true } = {}) {
  if (loggedIn) localStorage.setItem("fyp_token", "t");
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  return userEvent.setup();
}

const progress = (status, extra = {}) => ({
  status, repair_cycle: 0, elapsed_s: 75, tokens_used: 3240, error: null, log: [], ...extra,
});

test("without a login the login page is shown; wrong password shows the message", async () => {
  backend({ "POST /auth/login": [401, { detail: "Invalid e-mail or password." }] });
  const user = open("/", { loggedIn: false });
  await user.type(await screen.findByLabelText("E-mail"), "sara@example.com");
  await user.type(screen.getByLabelText("Password"), "wrong");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Invalid e-mail or password.");
  expect(screen.getByLabelText("E-mail")).toHaveValue("sara@example.com"); // the form is kept
});

test("register logs in and opens the empty project list", async () => {
  const b = backend({ "POST /auth/register": [201, USER], "POST /auth/login": { access_token: "new", user: USER }, "GET /projects": [] });
  const user = open("/register", { loggedIn: false });
  await user.type(await screen.findByLabelText("Name"), "Sara");
  await user.type(screen.getByLabelText("E-mail"), "sara@example.com");
  await user.type(screen.getByLabelText("Password"), "secret123");
  await user.click(screen.getByRole("button", { name: "Register" }));
  expect(await screen.findByText(/no projects yet/)).toBeInTheDocument();
  expect(localStorage.getItem("fyp_token")).toBe("new");
  expect(b.sent("POST /auth/register")).toEqual([{ name: "Sara", email: "sara@example.com", password: "secret123" }]);
});

test("an expired session goes back to the login page with a message", async () => {
  backend({ "GET /projects": [401, { detail: "Your session has expired. Please log in again." }] });
  open("/");
  expect(await screen.findByText("Your session has ended. Please log in again.")).toBeInTheDocument();
  expect(localStorage.getItem("fyp_token")).toBeNull();
});

test("a stopped backend gives a clear message and a retry", async () => {
  const b = backend({ "GET /auth/me": [500, undefined], "GET /projects": [] });
  const user = open("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("The server is not reachable");
  b.all["GET /auth/me"] = USER;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText(/no projects yet/)).toBeInTheDocument();
});

test("new project: empty text is blocked, a valid one opens the progress page", async () => {
  const b = backend({ "POST /projects": [201, PROJECT], "GET /projects/p1/progress": progress("ExtractingRequirements") });
  const user = open("/projects/new");
  const start = await screen.findByRole("button", { name: "Start project" });
  expect(start).toBeDisabled();
  expect(await screen.findByText(/recorded clinic example/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Describe the application you want"), "A small clinic");
  await user.click(start);
  expect(await screen.findByText("Agent log")).toBeInTheDocument();
  expect(b.sent("POST /projects")).toEqual([{ app_type: "BOOKING", title: null, client_request: "A small clinic" }]);
});

test("the progress page shows stage, time, tokens and log, and the next step", async () => {
  const log = [{ time: "2026-12-27T10:00:01", sender: "Orchestrator", receiver: "RequirementsAgent", type: "ExtractRequest", summary: "Extract the requirements." }];
  backend({ "GET /projects/p1/progress": progress("AwaitingEscalationAnswer", { log }) });
  open("/projects/p1");
  expect(await screen.findByText("1 min 15 s")).toBeInTheDocument();
  expect(screen.getByText("Extract the requirements.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Answer the questions" })).toHaveAttribute("href", "/projects/p1/questions");
});

test("a halted project shows the reason", async () => {
  backend({ "GET /projects/p1/progress": progress("Halted", { error: "Token budget reached." }) });
  open("/projects/p1");
  expect(await screen.findByRole("alert")).toHaveTextContent("The pipeline stopped: Token budget reached.");
});

test("questions: every one needs an answer; option and free text are sent", async () => {
  let status = "AwaitingEscalationAnswer";
  const b = backend({
    "GET /projects/p1/progress": () => progress(status),
    "GET /projects/p1/escalations": [question(6), question(7)],
    "POST /projects/p1/escalations/e6/answer": { open_questions: 1 },
    "POST /projects/p1/escalations/e7/answer": () => ((status = "AwaitingConfirmation"), { open_questions: 0 }),
  });
  const user = open("/projects/p1/questions");
  const send = await screen.findByRole("button", { name: "Send answers" });
  await user.click(screen.getByLabelText("Option B6"));
  expect(send).toBeDisabled();
  await user.click(within(screen.getByRole("group", { name: /R7/ })).getByLabelText("Another answer"));
  expect(send).toBeDisabled(); // free text is still empty
  await user.type(screen.getByLabelText("Your answer for R7"), "Only the doctor");
  await user.click(send);
  expect(await screen.findByRole("link", { name: "Check and confirm it" })).toBeInTheDocument();
  expect(b.sent("POST /projects/p1/escalations/e6/answer")).toEqual([{ answer: "Option B6" }]);
  expect(b.sent("POST /projects/p1/escalations/e7/answer")).toEqual([{ answer: "Only the doctor" }]);
});

function requirementsBackend(list, status = "AwaitingConfirmation") {
  const state = { list, status };
  const b = backend({
    "GET /projects/p1/progress": () => progress(state.status),
    "GET /projects/p1/interpretations": { threshold: 0.6, similarity_threshold: 0.8, interpretations: [] },
    "GET /projects/p1/requirements": () => state.list,
    "PUT /projects/p1/requirements/r1": ({ text }) => (state.list = [{ ...state.list[0], text }, ...state.list.slice(1)])[0],
    "DELETE /projects/p1/requirements/r1": () => ((state.list = state.list.slice(1)), [204, null]),
    "POST /projects/p1/requirements": ({ text }) => ((state.list = [...state.list, req(9, { text })]), [201, state.list.at(-1)]),
    "POST /projects/p1/requirements/confirm": () => ((state.status = "Designing"), state.list),
  });
  return b;
}

test("requirements: confidence and assumed are visible; edit, add and confirm work", async () => {
  const b = requirementsBackend([req(1), req(2, { status: "ASSUMED", confidence: 0.4 })]);
  const user = open("/projects/p1/requirements");
  expect(await screen.findByText(/the most common reading is used/)).toBeInTheDocument();
  expect(screen.getAllByRole("meter").map((m) => m.getAttribute("aria-valuenow"))).toEqual(["100", "40"]);

  await user.click(screen.getByRole("button", { name: "Edit R1" }));
  await user.clear(screen.getByLabelText("Text of R1"));
  await user.type(screen.getByLabelText("Text of R1"), "Changed text.");
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Changed text.")).toBeInTheDocument();

  await user.type(screen.getByLabelText("New requirement"), "The admin can add doctors.");
  await user.click(screen.getByRole("button", { name: "Add" }));
  expect(await screen.findByText("The admin can add doctors.")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Confirm requirements" }));
  expect(await screen.findByText("Agent log")).toBeInTheDocument();
  expect(b.sent("POST /projects/p1/requirements/confirm")).toHaveLength(1);
});

test("requirements: delete asks first, and an empty list cannot be confirmed", async () => {
  requirementsBackend([req(1)]);
  const user = open("/projects/p1/requirements");
  await user.click(await screen.findByRole("button", { name: "Delete R1" }));
  expect(screen.getByText("Requirement number 1.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Yes, delete" }));
  expect(await screen.findByText(/add at least one requirement/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Confirm requirements" })).toBeDisabled();
});

test("requirements cannot be changed in other stages", async () => {
  requirementsBackend([req(1, { status: "CONFIRMED" })], "Designing");
  open("/projects/p1/requirements");
  expect(await screen.findByText("CONFIRMED")).toBeInTheDocument();
  for (const name of ["Edit R1", "Delete R1", "Add", "Confirm requirements"])
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
});

test("interpretations: the confidence is the share of matching interpretations", async () => {
  const interpretation = (n, match) => ({
    round: 0, sample_no: n, requirements: [{ text: `Text ${n}`, category: "rule" }],
    scores: [{ code: "R1", text: "Reference text.", best_text: `Text ${n}`, similarity: match ? 0.95 : 0.41, match }],
  });
  backend({
    "GET /projects/p1/progress": progress("AwaitingConfirmation"),
    "GET /projects/p1/interpretations": {
      threshold: 0.6, similarity_threshold: 0.8, interpretations: [1, 2, 3, 4, 5].map((n) => interpretation(n, n <= 2)),
    },
  });
  open("/projects/p1/interpretations");
  expect(await screen.findByText("Reference text.")).toBeInTheDocument();
  expect(screen.getAllByText("✓ same")).toHaveLength(2);
  expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "40");
  expect(screen.getAllByText(/^Interpretation \d$/)).toHaveLength(5);
});

test.each([
  ["unknown", [404, { detail: "Project not found." }]],
  ["not valid", [422, { detail: "path.project_id: Input should be a valid UUID" }]],
])("a project id that is %s shows a clear message", async (_, answer) => {
  backend({ "GET /projects/x": answer, "GET /projects/x/progress": answer });
  open("/projects/x");
  expect(await screen.findByRole("alert")).toHaveTextContent(/^Project not found\.$/);
});

test("an unknown page shows a message, not a blank page", async () => {
  backend({});
  open("/nothing/here");
  expect(await screen.findByText("Page not found")).toBeInTheDocument();
});

test("log out forgets the token", async () => {
  backend({ "GET /projects": [], "POST /auth/logout": [204, null] });
  const user = open("/");
  await user.click(await screen.findByRole("button", { name: "Log out" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument());
  expect(localStorage.getItem("fyp_token")).toBeNull();
});

// ---------------------------------------------------------------- result page
const ROUTER = "app/routers/appointments.py";
const run = (cycle, status, extra = {}) => ({
  cycle, passed: status === "passed" ? 1 : 0, failed: status === "passed" ? 0 : 1, exit_code: status === "passed" ? 0 : 1,
  created_at: "2026-12-27T10:00:00", timed_out: false, duration_s: 1.4, failure_class: status === "passed" ? null : "ASSERTION",
  coverage: {}, results: [{ name: "test_no_double_booking", req: "R1", status, message: status === "passed" ? null : "assert 201 == 409" }],
  ...extra,
});
const results = (extra = {}) => ({
  max_repair_cycles: 3, notice: null,
  requirements: [
    { code: "R1", text: "No double booking.", coverage: "covered" },
    { code: "R2", text: "Something new.", coverage: "uncovered" },
  ],
  tests: [{ req: "R1", name: "test_no_double_booking", code: "def test_no_double_booking(): ..." }],
  files: [
    { path: "app/main.py", versions: [{ version: 0, repair_cycle: 0, content: "main code" }] },
    {
      path: ROUTER,
      versions: [
        { version: 0, repair_cycle: 0, content: "skeleton code" }, { version: 1, repair_cycle: 0, content: "first code" },
        { version: 2, repair_cycle: 1, content: "repaired code" },
      ],
    },
  ],
  scans: [{ cycle: 0, blocked: false, findings: [] }, { cycle: 1, blocked: false, findings: [] }],
  runs: [run(0, "failed"), run(1, "passed")],
  repairs: [{ cycle: 1, failure_class: "ASSERTION", resolved: true, error_summary: "assert 201 == 409", changed_files: [ROUTER] }],
  ...extra,
});

test("result: coverage, runs, the repair and every file version are shown", async () => {
  backend({ "GET /projects/p1/progress": progress("BundleReady"), "GET /projects/p1/results": results() });
  const user = open("/projects/p1/results");
  expect(await screen.findByText("covered")).toBeInTheDocument();
  expect(screen.getByText(/No test was written for R2/)).toBeInTheDocument();
  expect(screen.getByText("0 passed, 1 failed")).toBeInTheDocument();
  expect(screen.getByText("1 passed, 0 failed")).toBeInTheDocument();
  expect(screen.getByText("Repair cycles (1 of at most 3)")).toBeInTheDocument();
  expect(screen.getByText("solved")).toBeInTheDocument();
  expect(screen.getAllByText("not blocked")).toHaveLength(2);

  expect(screen.getByLabelText("File")).toHaveValue(ROUTER); // a file of the Developer Agent, newest version
  expect(screen.getByText("repaired code")).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("Version"), "1 (first code)");
  expect(screen.getByText("first code", { selector: "code" })).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("File"), "app/main.py");
  expect(screen.getByText("main code")).toBeInTheDocument();
  expect(screen.getByLabelText("Version")).toHaveValue("0");
});

test("result: RepairEscalated shows the coverage report and the blocked scan", async () => {
  const finding = { test_id: "B602", severity: "HIGH", confidence: "HIGH", path: ROUTER, line: 5, message: "shell=True" };
  backend({
    "GET /projects/p1/progress": progress("RepairEscalated", { repair_cycle: 3 }),
    "GET /projects/p1/results": results({
      notice: { failure_class: "SECURITY_BLOCK", cycles: 3, error_summary: "x" },
      requirements: [{ code: "R1", text: "No double booking.", coverage: "failing" }],
      scans: [{ cycle: 3, blocked: true, findings: [finding] }], runs: [run(0, "failed")],
    }),
  });
  open("/projects/p1/results");
  expect(await screen.findByText(/still fails after 3 repair cycles \(SECURITY_BLOCK\)/)).toBeInTheDocument();
  expect(screen.getByText("failing")).toBeInTheDocument();
  expect(screen.getByText("blocked")).toBeInTheDocument();
  expect(screen.getByText(/B602 \(HIGH severity, HIGH confidence\)/)).toBeInTheDocument();
});

test("result: before the build there is a simple message", async () => {
  const empty = results({ files: [], tests: [], runs: [], scans: [], repairs: [] });
  backend({ "GET /projects/p1/progress": progress("AwaitingConfirmation"), "GET /projects/p1/results": empty });
  open("/projects/p1/results");
  expect(await screen.findByText(/appears here after you confirm/)).toBeInTheDocument();
});

test("a finished project links to the result and shows that no repair was needed", async () => {
  backend({ "GET /projects/p1/progress": progress("BundleReady") });
  open("/projects/p1");
  expect(await screen.findByRole("link", { name: "See the result" })).toHaveAttribute("href", "/projects/p1/results");
  expect(screen.getByText("Not needed: the first code passed.")).toBeInTheDocument();
});
