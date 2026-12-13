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

Return focus to the browser or sign in again. Only a trusted local operator should run this command. Administration manages upcoming events, including seat additions and deletion of events without booking history.

Optional fictional demo fixtures can be inserted with `.\.venv\Scripts\python dev.py seed`. Fifteen events use DEMO-prefixed codes. Twelve series receive a new occurrence on reseeding after their previous start. The three original sample codes are insert-once. Existing rows, dates and inventory are preserved.

Stop both servers with Ctrl+C in their terminals. Use `docker compose -f compose.dev.yaml stop` to stop PostgreSQL while retaining data.

## Verification

The [test report](docs/TEST-REPORT.md) records the Windows clean installation and its limitations. These commands use the local test fixture. The [GitHub Actions workflow](.github/workflows/checks.yml) has not been verified on a hosted runner.

```powershell
docker compose -p incubyte-registration-test -f compose.test.yaml up -d --wait
$env:DATABASE_URL = 'postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test'
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m alembic check
.\.venv\Scripts\python -m pytest -q
docker compose -p incubyte-registration-test -f compose.test.yaml down
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
.\.venv\Scripts\python e2e.py --browser chrome
```

The last command requires installed Chrome and Docker. It starts an isolated temporary database and its own servers on ports 18000 and 15173. See the [README](README.md) for alternative setup commands.

## Visual assets

Category photography under frontend/public/events is downloaded from Unsplash under the [Unsplash License](https://unsplash.com/license). These are category illustrations. Source links by filename follow.

- [music.jpg](https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=960&h=540&fit=crop&q=82&fm=jpg)
- [tech.jpg](https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=960&h=540&fit=crop&q=82&fm=jpg)
- [art.jpg](https://images.unsplash.com/photo-1452860606245-08befc0ff44b?w=960&h=540&fit=crop&q=82&fm=jpg)
- [sports.jpg](https://images.unsplash.com/photo-1546519638-68e109498ffc?w=960&h=540&fit=crop&q=82&fm=jpg)
- [food.jpg](https://images.unsplash.com/photo-1414235077428-338989a2e8c0?w=960&h=540&fit=crop&q=82&fm=jpg)
- [theatre.jpg](https://images.unsplash.com/photo-1507924538820-ede94a04019d?w=960&h=540&fit=crop&q=82&fm=jpg)
- [outdoors.jpg](https://images.unsplash.com/photo-1552674605-db6ffd4facb5?w=960&h=540&fit=crop&q=82&fm=jpg)
- [comedy.jpg](https://images.unsplash.com/photo-1478737270239-2f02b77fc618?w=960&h=540&fit=crop&q=82&fm=jpg)
- [jazz.jpg](https://images.unsplash.com/photo-1415201364774-f6f0bb35f28f?w=960&h=540&fit=crop&q=82&fm=jpg)
- [dance.jpg](https://images.unsplash.com/photo-1508700929628-666bc8bd84ea?w=960&h=540&fit=crop&q=82&fm=jpg)
- [film.jpg](https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=960&h=540&fit=crop&q=82&fm=jpg)
- [photo.jpg](https://images.unsplash.com/photo-1452587925148-ce544e77e70d?w=960&h=540&fit=crop&q=82&fm=jpg)

- The Eventra ticket emblem and ticket layout were created for this project with OpenAI Codex. The barcode is decorative.
- The [concert photograph](https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=1600&q=85&fit=crop&fm=jpg) is bundled as frontend/public/concert.jpg under the [Unsplash License](https://unsplash.com/license). CSS applies a color treatment and a responsive crop.
- DM Sans Variable is bundled by Fontsource under the SIL Open Font License 1.1. Lucide React supplies interface icons. Copies of both license notices ship in the frontend public directory.
