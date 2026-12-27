# Code map: from the SRDS to the code

Paths start at `backend/app/` if nothing else is written. Every entry says what the code does in simple words.
"Later" means: not part of the 30% scope.

## The path of one request
1. `api/projects.py` `create_project`: stores the client's text and starts the pipeline.
2. `orchestrator/graph.py` `Orchestrator`: goes from state to state (Figure 5.15) and calls the agents.
3. `agents/requirements_agent.py`: makes the requirement list and the 5 interpretations. `services/confidence_scorer.py` compares them.
4. The client answers (`api/escalations.py`) and confirms (`api/requirements.py`).
5. `agents/architect_agent.py`: makes the design. `services/template_engine.py` checks it and writes the skeleton files.
6. `agents/developer_agent.py`: writes the code. `agents/qa_repair_agent.py` writes the tests.
7. `services/security_scanner.py`: scans the code. `services/sandbox_runner.py` runs the tests in Docker.
8. A test fails: back to the Developer Agent, at most 3 times. All pass: BundleReady.

## M1 Orchestrator and messages (Muhammad Hammad)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-OR-01, Figure 5.15 | `orchestrator/graph.py` `Orchestrator._build`, `run_pipeline` | Builds the state machine with LangGraph: one node per state. After every step the state is saved, so a restart continues there (`recover`). |
| FR-OR-02 | `agents/base_agent.py` `BaseAgent.ask`; `schemas/` | Every answer of the language model is checked against a Pydantic schema. A wrong answer is sent back once with the error. |
| FR-OR-03 | `orchestrator/graph.py` `Orchestrator._invoke` | Only the orchestrator calls agents and saves their results. Agents never call each other. |
| FR-OR-04 | `orchestrator/routing.py` `route_after_scan`, `route_after_tests` | The cycle counter is compared with the maximum (3). After that the state is RepairEscalated. |
| FR-OR-05 | `orchestrator/graph.py` `_ask_client`, `submit_answer` | Every question is one row in `escalations`. The answer, the user and the time are added later. |
| FR-OR-06 | `services/llm_client.py` `LLMClient._log_call`; `orchestrator/graph.py` `_log` | Every model call is saved with tokens and time. Every message between agents is saved too. |
| FR-OR-07 | `services/llm_client.py` `check_budget`; `orchestrator/graph.py` `_halt_project` | Before each call the token budget is checked. A platform error moves the project to Halted. Resume and abort: later. |
| FR-OR-08 | `orchestrator/routing.py` `escalation_gate`, `route_after_tests` | The rules know the configurations. A page to choose them comes later (UC-10). |

### Decision table R1 to R13 (Section 5.6), all in `orchestrator/routing.py`
| Function | Simple explanation |
|---|---|
| `escalation_gate` (R1, R2) | Low confidence and fewer than 2 rounds: ask the client. Otherwise go on. |
| `resolve_by_majority` (used with R2) | After 2 rounds the most common reading is used, and the requirement is marked "assumed". |
| `route_after_scan` (R3 to R5) | Dangerous code is not executed: repair it, or escalate when no cycle is left. |
| `route_after_tests` (R6 to R9) | All tests pass: BundleReady. A test fails: repair, or escalate when no cycle is left. |
| `route_after_repair_answer` (R10 to R12) | The client's decision after RepairEscalated. The rule is ready, the page comes later (UC-06). |
| `halt` (R13) | An error in any step moves the project to Halted. |

## M2 Requirements Agent and escalation (Muhammad Hammad)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-RQ-01 | `agents/requirements_agent.py` `extract` | Turns the client's text into a list with code, text and category. |
| FR-RQ-02, Section 5.6.3 | `extract`, `_sample`; `services/confidence_scorer.py` `ConfidenceScorer.score`, `same_meaning` | 1 list at temperature 0 and 5 at temperature 0.8. Confidence = how many of the 5 contain the same requirement. |
| FR-RQ-03, UC-03 | `agents/requirements_agent.py` `generate_question` | Writes one question. The options are the readings that do not agree. |
| FR-RQ-04 | `agents/requirements_agent.py` `re_extract` | After the answers only the asked requirements are extracted again. |
| FR-RQ-05 | `orchestrator/graph.py` `_resolve_by_majority` | What is still unclear after 2 rounds is decided by majority and marked "assumed". |
| FR-RQ-06, UC-04 | `api/requirements.py` `confirm_requirements` | The pipeline waits here until the client confirms. User and time are saved. |

## M3 Architect Agent and template (Muhammad Hammad)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-AR-01 | `agents/architect_agent.py` `design` | Makes the design: one table, the API endpoints and the page list. |
| FR-AR-02 | `services/template_engine.py` `TemplateEngine.validate` | Checks types, names and reserved routes. Returns a list of clear errors. |
| FR-AR-03 | `orchestrator/graph.py` `_designing` | A wrong design is corrected once. The second time the project is Halted. |
| FR-AR-04 | `services/template_engine.py` `TemplateEngine.skeleton`; `templates/booking/` | Fills the fixed template. The Developer Agent writes into these files. |

## M4 Web interface and users (Muhammad Hammad)
| SRDS | File | Simple explanation |
|---|---|---|
| FR-UI-01, UC-01 | `api/auth.py`, `core/security.py`; `frontend/src/pages/Login.jsx`, `Register.jsx` | Passwords are stored as bcrypt hash. The login token (JWT) is valid for 24 hours. |
| FR-UI-02, UC-02, UC-03 | `frontend/src/pages/NewProject.jsx`, `Questions.jsx` | The client describes the application and answers questions with options or own text. |
| FR-UI-03, UC-04 | `frontend/src/pages/Requirements.jsx`, `Interpretations.jsx` | Shows the confidence of every requirement and why. Edit, add, delete, confirm. |
| FR-UI-04, UC-07 | `frontend/src/pages/Progress.jsx`; `api/progress.py` `get_progress` | Shows stage, repair cycle, time and agent log. Asks the server every 2 seconds (WebSocket: later). |
| FR-UI-05 (part) | `frontend/src/pages/Results.jsx`; `api/results.py` `get_results` | Shows tests per requirement, repairs, scans and code. Decision buttons and download: later. |
| Section 4.2 (4) | `api/deps.py` `get_visible_project` | A client can open only their own projects. |

## M5 Developer Agent (Muhammad Azeen Waqas)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-DV-01 | `agents/developer_agent.py` `generate` | Writes the model, the schemas and the router for one entity. Frontend code: later. |
| FR-DV-02 | `agents/developer_agent.py` `repair` | Gets the error and may change only the implicated files. |
| FR-DV-03 | `services/build.py` `save_files` | Every version of a file is saved with its version number and repair cycle. |
| D26 | `agents/conventions.py` | The rules for the API that code and tests both follow. |

## M6 Docker sandbox (Muhammad Azeen Waqas)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-SB-01, FR-SB-02 | `services/sandbox_runner.py` `SandboxRunner.run`; `sandbox/Dockerfile` | A new container for every run: no network, not root, 2 CPU, 2 GB, 300 seconds. |
| FR-SB-03 | `services/sandbox_runner.py` `SandboxRunner.run` | Returns output, exit code and test report. The container is always removed. |

## M7 QA/Repair Agent (Muhammad Azeen Waqas)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-QA-01 | `agents/qa_repair_agent.py` `generate_tests` | Writes Pytest tests. Each has a mark with its requirement, for example `req("R1")`. |
| FR-QA-02 | `agents/qa_repair_agent.py` `run_tests`, `coverage` | Runs the tests and says for each requirement: covered, partially covered, failing or uncovered. |
| FR-QA-03 | `agents/qa_repair_agent.py` `classify`, `build_repair_request` | Finds the failure class and the files that are probably wrong. |
| FR-QA-04, FR-QA-05 | `orchestrator/graph.py` `_repairing`, `_apply` | The repair loop: count the cycle, repair, scan, test again. |

## M8 Security (Muhammad Azeen Waqas)
| SRDS | File and function | Simple explanation |
|---|---|---|
| FR-SD-01 | `services/security_scanner.py` `SecurityScanner.scan` | Bandit reads the code before every test run. The code is not executed for this. |
| FR-SD-02 | `services/security_scanner.py`; `orchestrator/routing.py` `route_after_scan` | High severity and high confidence: the code is blocked (SECURITY_BLOCK) and must be repaired. |
| FR-SD-03, FR-SD-04 | later | Staging bundle and demo container. |

## Shared base (Muhammad Hammad)
| SRDS | File | Simple explanation |
|---|---|---|
| Figure 5.4 | `models/__init__.py` | The database tables with the names of the SRDS. |
| Section 4.3.4 | `services/llm_client.py` `FakeProvider`, `GeminiProvider`; `fake_llm/` | One door to the language model: recorded answers or Google Gemini. |
| Sections 3.1, 4.1 | `core/config.py` `Settings` | All limits in one place. Values and keys come from `.env`. |

## Tests
Unit and API tests are in `backend/tests`, component tests in `frontend/src/test`. `scripts/smoke_test.ps1` runs the complete flow.
