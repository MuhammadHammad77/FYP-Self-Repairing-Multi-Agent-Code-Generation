# Self-Repairing Multi-Agent Code Generation for CRUD Web Applications with Confidence-Based Human Escalation

Final Year Project of Muhammad Hammad (M1–M4) and Muhammad Azeen Waqas (M5–M8).

The system turns a client's plain-language request into a tested CRUD web application
(booking or inventory). Four LLM agents (Requirements, Architect, Developer, QA/Repair)
are coordinated by a LangGraph orchestrator. The design is in [`docs/SRDS.pdf`](docs/SRDS.pdf);
decisions are in [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Requirements
Windows 11 with PowerShell, Git, Python 3.12, Node.js 20+, Docker Desktop (WSL 2 engine),
at least 15 GB free disk.

## Setup (once)
```powershell
cd C:\fyp
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend; npm.cmd install; cd ..
docker build -t fyp-sandbox:latest sandbox
copy .env.example .env
```

## Create an Administrator (once)
Registration on the website creates only Clients. Create the Administrator with:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\create_admin.ps1 -Name "Admin" -Email admin@example.com
```
The script asks for the password twice (hidden). It is stored only as a bcrypt hash.

## Run
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
```
Backend: http://127.0.0.1:8000/api/health — Frontend: http://localhost:5173

Add `-Fake` for the demo without internet (recorded answers, always one failed test and one repair).
For Google Gemini, set `LLM_MODE=real` and `GOOGLE_API_KEY` in `.env`. Step by step: [`docs/DEMO.md`](docs/DEMO.md).
Where each SRDS item is in the code: [`docs/CODE_MAP.md`](docs/CODE_MAP.md).

## Test
```powershell
cd backend; .venv\Scripts\python.exe -m pytest      # includes real Docker sandbox tests
cd ..\frontend; npm.cmd test; npm.cmd run build; cd ..   # component tests, then the build
powershell -ExecutionPolicy Bypass -File scripts\smoke_test.ps1   # full flow through the API, fake LLM mode
```

## Folders
| Folder | What is inside |
|---|---|
| `backend/app` | FastAPI app: `api`, `core`, `models`, `schemas`, `orchestrator`, `agents`, `services`, `templates/booking`, `fake_llm` |
| `backend/tests` | Pytest tests |
| `frontend` | React + Vite + Tailwind web interface |
| `sandbox` | Dockerfile of the test sandbox (Python, pytest, no network, non-root) |
| `scripts` | `check_env.ps1`, `start_all.ps1`, `create_admin.ps1`, `smoke_test.ps1` |
| `docs` | SRDS, proposal, decisions, demo guide, code map |
| `workspaces` | Generated projects (git-ignored) |

Work happens on the `hammad` branch and is merged through pull requests.
