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
