# Decisions and SRDS reconciliation

This log records decisions that affect implementation. The approved SRDS controls unless the supervisor approves a change. Do not silently reconcile conflicting source documents in code.

## Baseline decisions

| Topic | Implementation baseline | Rationale/source |
|---|---|---|
| Product name | RepairFlow (working product name); retain the formal FYP title in academic material | Team naming choice; formal title remains the SRDS title |
| Supported applications | Booking and inventory CRUD only | SRDS scope |
| Generated stack | Fixed FastAPI + React + PostgreSQL template | SRDS scope |
| Platform persistence | SQLite | SRDS design |
| Requirements interpretations | Five sampled interpretations; default threshold `0.6` | SRDS confidence and escalation algorithm |
| Clarification rounds | At most two | SRDS requirements workflow |
| Automated repairs | At most three cycles; test the final allowed repair before escalating | SRDS bounded repair algorithm |
| Sandbox | Fresh isolated Docker container; no network, non-root, resource/time limits; 300 seconds, 2 CPU cores, 2 GB memory | SRDS security and performance requirements |
| Execution/deployment | Staging/demo bundle only; never production deployment | SRDS security requirement |

## Known proposal/SRDS differences

The proposal form describes a consistency check with three interpretations and a sandbox limit of 120 seconds, 1 CPU, and 512 MB. The SRDS specifies five sampled interpretations and 300 seconds, 2 CPU cores, and 2 GB. This documentation follows the SRDS values. Confirm with the supervisor if the proposal needs formal amendment; do not implement mixed values.

## Open decisions

Add an entry before making a material choice not settled by the SRDS. Include the question, options, owner, decision/date, and whether the supervisor approved it. Resolve at least:

- (Settled 2026-12-10, see below) Repository folder structure.
- Exact Gemini flash model name (set in `.env`), checked online in Phase 2 and confirmed by the SRDS cost test.
- Final approved benchmark specifications and scripted answer sets.
- Any framework or interface detail not fixed by the SRDS, while preserving the required stack and security boundaries.


## Decisions approved by Muhammad Hammad on 2026-12-10

| # | Topic | Decision | Why |
|---|---|---|---|
| D1 | Repository | New repo `FYP-Self-Repairing-Multi-Agent-Code-Generation`; folder `C:\fyp`; old attempt moved to `C:\fyp_backup_20261210`. Work on branch `hammad`, merge by pull request. | Fresh start. |
| D2 | LLM provider | Google Gemini (flash model) through `langchain-google-genai`. `LLM_MODE=fake` (default, recorded responses, no internet) or `real`. | Proposal technology list. |
| D3 | Module ownership | Superseded by D10. (Was: Hammad builds the M5–M8 parts on branch `hammad`.) | See D10. |
| D4 | Bandit results | The ER diagram has no table for scan results. Each `ScanResult` is stored in `agent_messages` (sender `SecurityScanner`). | No new table; matches the SRDS tables. |
| D5 | Similarity scores | The `same_meaning` scores per requirement are stored inside `interpretations.content` (JSON). | UI can explain matches without a new column. |
| D6 | Progress updates | Progress page polls every 2 seconds for the 30% demo; WebSocket (FR-UI-04) comes later. | Simpler first version. |
| D7 | Guidance cycle reset | No conflict: guidance sets `cycle = 0` (Figure 5.15), then entering Repairing does `cycle++`, so the guided repair is cycle 1 (rule R10). Implemented this way when UC-06 is built. | Corrected 2026-12-10. |
| D8 | BundleReady | For the 30% demo, BundleReady means all tagged tests pass; the staging bundle zip (FR-SD-03) is built later. | Bundle is out of the 30% scope. |
| D9 | Sandbox image | Python only for now (no Node.js), because frontend generation is not in the 30% scope. FR-SB-01 asks for Node.js later. | Smaller image, faster runs. |
| D10 | Branches and owners | Branch `hammad`: M1–M4 and the shared base (core config, database models, auth, LLM client, scripts, docs, CLAUDE.md, README). Branch `azeen`: M5–M8 (Developer Agent, Docker sandbox, QA/Repair Agent, security scanner, staging bundle). One PR per branch per phase; merge `hammad` first, then update `azeen` from main, test, merge `azeen`. Normal merge commits, no force-push. Each module file has an owner header. | Approved by Muhammad Hammad on 2026-12-10. |
| D11 | M6 history | M6 sandbox code was first committed on branch hammad in Phase 1; from Phase 2 on, M5–M8 work is on branch azeen. | History is not rewritten. |

## Decisions of Phase 3 (2026-12-27)

| # | Topic | Decision | Why |
|---|---|---|---|
| D12 | Question options | `escalations` has one text column for the question (Figure 5.4). It stores JSON: code, round, question, options. | No new column; matches the SRDS tables. |
| D13 | Checkpoints | LangGraph checkpoints are in their own file `backend/checkpoints.db`. | The platform database keeps exactly the 18 SRDS tables. |
| D14 | Fewer than 3 valid interpretations | The pipeline moves to Halted. The SRDS (UC-02, 4a) only says "the administrator is notified". | A confidence from 1 or 2 interpretations is not reliable. |
| D15 | "This is not needed." | Extra option when some interpretations do not contain the requirement. Choosing it removes the requirement without an LLM call. | The interpretations also disagree about whether it is wanted at all. |
| D16 | Client edits | A requirement written or changed by the client gets confidence 1.0 and is no longer "assumed". | It is the client's own text. |
| D17 | Agent interface | `BaseAgent.run(message)` takes and returns a Pydantic message; Figure 5.3 shows `run(state)`. | FR-OR-02 and FR-OR-03: agents exchange messages, only the Orchestrator changes the state. |
| D18 | Threshold of `same_meaning` | `SIMILARITY_THRESHOLD=0.8` in `.env`. It must be tuned with real Gemini embeddings (Phase 7), because sentences with opposite meaning can also be similar. | Fake mode uses simple word-based embeddings. |

## Decisions of Phase 5 (2026-12-27)

| # | Topic | Decision | Why |
|---|---|---|---|
| D19 | Size of a design | Exactly one table (`MAX_TABLES = 1`). People such as a doctor are text columns. The list format allows more tables later. | 30% scope: one generated CRUD module. |
| D20 | Structured errors | `TemplateEngine.validate` returns `SpecError` objects (code, where, message). Figure 5.3 shows a list of strings. | FR-AR-02 asks for structured errors; `str(error)` gives the text. |
| D21 | Self-correction | An answer that is not valid JSON for the schema is repeated once (FR-OR-02). A design that breaks template rules is corrected once (FR-AR-03). After that: Halted. | These are two different checks in the SRDS. |
| D22 | Skeleton files | Stored in `code_files` as version 0 and written to `workspaces/<project_id>`. The Developer Agent starts with version 1 (UC-05 step 2). | Every file version stays visible. |
| D23 | Users of the generated app | The template reads the user name and role from the headers `X-User-Name` and `X-User-Role`. This is not a real login and not safe for production. | Requirements about roles can be tested without generating a login. |

## Decisions of Phase 6 (2026-12-27)

| # | Topic | Decision | Why |
|---|---|---|---|
| D24 | Order of the pull requests | Phase 6 has three: hammad (records, results API, Result page), azeen (Developer Agent, QA/Repair Agent, security scanner), hammad (repair loop in the orchestrator, smoke test). | The orchestrator (M1) needs the agents (M5-M8), and `main` must work after every merge. |
| D25 | Coverage and repair requests | The coverage per requirement (`TestRunReport`) and the `RepairRequest` are read from `agent_messages`, like the scan results in D4. | Figure 5.4 has no columns for them. |
| D26 | API conventions | The Developer Agent and the QA/Repair Agent get the same rules (`agents/conventions.py`): status codes, own records, "now". | The QA/Repair Agent does not see the code, so both need the same understanding of the design. |
| D27 | Order of failure classes | TIMEOUT, then DEPENDENCY or SYNTAX_IMPORT, then ASSERTION, else RUNTIME. | An earlier problem hides the later ones. |
| D28 | Implicated files | Files named in the error output; for a wrong result (ASSERTION) or a TIMEOUT the router. After a repair that did not help: all three files. Fixed template files and tests are never changed by a repair. | FR-DV-02: change only implicated files, but do not get stuck on a wrong guess. |
| D29 | Bandit outside the sandbox | Bandit runs on the PC, because it only reads the code. `# nosec` comments and `.bandit` files in the generated code are ignored. | Generated code cannot switch its own check off, and it never runs outside the sandbox. |
| D30 | Requirement without a test | The QA/Repair Agent is asked once more. If there is still no test, the requirement is shown as "uncovered" and the project can still reach BundleReady. | Rule R6 looks only at the tagged tests; the Result page shows a clear warning. |
| D31 | Fake mode | The recorded code has one mistake on purpose (it does not check that the doctor is free), so one test fails and the first repair corrects it. New or changed requirements have no recorded test. | The demo always shows one repair; the test run in the sandbox is real also in fake mode. |
| D32 | Records per cycle | Files, test runs and repairs are stored once per cycle number, so a repeated step stores nothing twice. When UC-06 (guidance) is built, the cycle starts again at 1: the records then also need the round. | Not needed before UC-06. |

## Decisions of Phase 7 (2026-12-27)

| # | Topic | Decision | Why |
|---|---|---|---|
| D33 | Gemini model | `gemini-3.1-flash-lite` instead of `gemini-3.8-flash`. | The newer Flash models ignore the temperature setting, but FR-RQ-02 needs temperature 0 and 0.8. In our test it also answered in about 2 seconds, while 3.8 Flash was often overloaded. |
| D34 | Tuning of `same_meaning` | `SIMILARITY_THRESHOLD=0.92` in real mode, with the task text for sentence similarity in front of each sentence. Two sentences with different numbers never have the same meaning. Fake mode keeps 0.8. Replaces the value of D18. | Measured with 22 sentence pairs and 3 requests. Embeddings hardly see the difference between "24 hours" and "1 hour". |
| D35 | Independent interpretations | The prompt of the 5 interpretations asks for one possible reading of the open points. The reference list uses the most likely one. | With the same prompt for all, the 5 answers were almost equal: 100% confidence and no question, also for details the client never wrote. |
| D36 | Waiting after an error | Retries wait 10, 20 and 40 seconds. A call without an answer fails after 120 seconds. | The free Gemini plan has a limit per minute. Without a time limit a silent server blocked the pipeline forever. |

Known limit: embeddings also give a high similarity to some sentences with another meaning ("own appointments" and
"all appointments": 0.94). Then no question is asked. The client can still see and correct this before confirming.
