# CLAUDE.md - instructions for AI assistants working in this repository

## Project summary
"Self-Repairing Multi-Agent Code Generation for CRUD Web Applications with Confidence-Based
Human Escalation" (FYP). A client describes a booking (later: inventory) application in plain
language. Four LLM agents - Requirements, Architect, Developer, QA/Repair - coordinated by a
LangGraph orchestrator turn it into a tested CRUD application.

- Consistency-based escalation: 1 reference extraction (temperature 0) + 5 interpretations
  (temperature 0.8). Confidence = fraction of interpretations with a matching requirement
  (`same_meaning`, embeddings). Below 0.6 -> clarification question. Max 2 rounds, then
  majority vote and status "assumed".
- Bounded repair: Bandit scan, then tests in a Docker sandbox. At most 3 repair cycles
  (4 test runs), then RepairEscalated.

The SRDS (`docs/SRDS.pdf`) is the source of truth. Use exactly its names: classes, tables
(Figure 5.4), states (Figure 5.15), enums and failure classes. Decisions and known gaps are in
`docs/DECISIONS.md`.

Team: Muhammad Hammad (M1-M4), Muhammad Azeen Waqas (M5-M8).

## Fixed SRDS values
Threshold 0.6, 5 interpretations, 2 clarification rounds, 3 repair cycles, sandbox 300 s /
2 CPU / 2 GB / no network / non-root, token budget 300,000 per project, JWT 24 h.

## Working rules
1. Plan first; implement only the approved plan. Ask before changing the plan.
2. Test everything yourself after every step; fix and re-run until it passes. Never say "done"
   without real passing test output from this session.
3. Keep it simple: smallest version that works end to end. No features outside the plan.
4. Explain in simple English.
5. Never delete the user's files - move them to a backup folder.
6. Never push to `main`. Branch `hammad` = M1-M4 + shared base (config, models, auth, LLM client,
   scripts, docs). Branch `azeen` = M5-M8. Tests go with their code. Each module file starts with
   an owner header, e.g. "Module M6 – Docker Sandbox Runtime – owner: Muhammad Azeen Waqas –
   implements FR-SB-01..03". Per phase: one PR per changed branch; merge hammad first, then merge
   main into azeen, test, merge azeen; merge only when all tests pass; normal merge commits, no
   force-push, never delete the branches; then bring both branches equal to main. See DECISIONS D10.
7. Never put API keys or passwords in code, logs, commits or chat. Keys only in `.env`.
8. Ask before anything that cannot be undone.
9. Generated code runs ONLY inside the Docker sandbox, never on the host.
10. Windows + PowerShell only (no WSL Ubuntu). Call npm as `npm.cmd`. Backend venv: `backend\.venv`.
11. All automated tests use `LLM_MODE=fake` (no internet, no API key).

## Each phase ends with
`scripts\check_env.ps1` PASS, all backend tests PASS, `npm.cmd test` PASS (from Phase 4),
`npm.cmd run build` OK, smoke test PASS
(from Phase 3), the app starts, then a PHASE REPORT and a pull request.

## Commands
```powershell
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1
cd backend; .venv\Scripts\python.exe -m pytest
cd frontend; npm.cmd test; npm.cmd run build
powershell -ExecutionPolicy Bypass -File scripts\smoke_test.ps1
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
```
