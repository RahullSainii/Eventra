# Eventra local development

Use Python 3.12, Docker Desktop with Linux containers, Node.js 24 and npm 11. Run these PowerShell commands at the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python dev.py setup
npm --prefix frontend ci
.\.venv\Scripts\python dev.py serve
```

In a second terminal at the same root run `npm --prefix frontend run dev` and open http://127.0.0.1:5173. Vite proxies /api to Uvicorn on 127.0.0.1:8000. A production host must provide equivalent same-origin routing and a history fallback for the SPA.

Setup generates independent local secrets in the ignored .env on first use, starts PostgreSQL on loopback port 5433 with a named volume and applies Alembic migrations. Keep .env with that volume across restarts. The generated DATABASE_URL targets eventra_dev. Development commands ignore inherited database URLs. The automated backend suite uses a separate temporary database on port 55432.

Register, then sign in. The access token lives in memory for up to 15 minutes. A hard refresh requires signing in again. The account screen shows your UUID. For local administrator access, verify the email and copy that UUID, then run:

```powershell
$accountId = Read-Host "Development account UUID"
.\.venv\Scripts\python dev.py promote $accountId
```

Return focus to the browser or sign in again. Only a trusted local operator should run this command. Administration currently verifies role access only.

Optional demo fixtures can be inserted with `.\.venv\Scripts\python dev.py seed`. Three clearly marked development events are inserted once per event code. Repeating the command preserves existing rows, dates and inventory. Event screens are planned for a later slice.

Stop both servers with Ctrl+C in their terminals. Use `docker compose -f compose.dev.yaml stop` to stop PostgreSQL while retaining data.

## Verification

```powershell
docker compose -p incubyte-registration-test -f compose.test.yaml up -d --wait
$env:DATABASE_URL = 'postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test'
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Visual assets

- The Eventra ticket emblem and ticket layout were created for this project with OpenAI Codex. The barcode is decorative.
- The [concert photograph](https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=1600&q=85&fit=crop&fm=jpg) is bundled as frontend/public/concert.jpg under the [Unsplash License](https://unsplash.com/license). CSS applies a color treatment and a responsive crop.
- DM Sans Variable is bundled by Fontsource under the SIL Open Font License 1.1. Lucide React supplies interface icons. Copies of both license notices ship in the frontend public directory.
