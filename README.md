# Eventra

Eventra is an event ticket booking SPA built for the Incubyte TDD kata. Customers register, sign in, filter upcoming events, book tickets and cancel eligible bookings. Administrators manage event details and seat additions. Events with any booking history stay available for historical references.

![Upcoming events with prices and availability](docs/screenshots/discovery.png)

| [Sign in](docs/screenshots/login.png) | [Book tickets](docs/screenshots/booking.png) | [My Bookings](docs/screenshots/history.png) |
|---|---|---|
| ![Sign in](docs/screenshots/login.png) | ![Quantity and total](docs/screenshots/booking.png) | ![Booking history](docs/screenshots/history.png) |

[Administrator dashboard](docs/screenshots/dashboard.png) · [Create event](docs/screenshots/creation.png) · [Mobile tickets](docs/screenshots/mobile.png)

## Run locally

Use Python 3.12, Node.js 24 with npm 11, Docker with Linux containers and Compose v2. Start Docker first. Run commands at the repository root. The first install needs network access. Windows PowerShell was tested. The POSIX commands are equivalents for macOS and Linux.

**PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
.\.venv\Scripts\python dev.py setup
.\.venv\Scripts\python dev.py seed
.\.venv\Scripts\python dev.py serve
```

**POSIX shell**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
.venv/bin/python dev.py setup
.venv/bin/python dev.py seed
.venv/bin/python dev.py serve
```

In a second terminal run `npm --prefix frontend run dev`. Open [Eventra](http://127.0.0.1:5173). Vite proxies `/api` to FastAPI on port 8000. [API documentation](http://127.0.0.1:8000/docs) is available while the server runs.

- `setup` generates independent `EVENTRA_DB_PASSWORD` and `JWT_SECRET` values in ignored `.env`, starts PostgreSQL 17 on loopback port 5433 and runs `alembic upgrade head`. Rerun setup after pulling migrations. Keep the file paired with its database volume. If supplying your own values, use at least 32 random URL-safe characters per secret. Development commands construct `DATABASE_URL` for `eventra_dev` and ignore inherited database URLs.
- `seed` is optional. A new database gets 15 fictional events, including sold-out examples. See [development notes and asset credits](DEVELOPMENT.md) for reseeding behavior.
- Register a customer and sign in. For a separate administrator, register a second account. Check its email in My account and copy its UUID. A trusted local operator can run `.\.venv\Scripts\python dev.py promote ACCOUNT_UUID` or `.venv/bin/python dev.py promote ACCOUNT_UUID`, replacing the placeholder. Sign in again. Public registration cannot grant this role.
- Stop the servers with Ctrl+C. Run `docker compose -f compose.dev.yaml stop` to retain development data.

## Verification

The Windows clean installation passed **154 distinct automated tests** across 107 backend tests, 42 frontend tests and five Playwright workflows in Chrome. Backend coverage was 96.79% for statements and 88.24% for branches. Firefox and WebKit could not launch on the test host. The accessibility checks were limited, and hosted GitHub Actions and the POSIX instructions remain unverified. See the [test report](docs/TEST-REPORT.md) for the scope and temporary port changes.

In a separate terminal, activate the virtual environment with `.\.venv\Scripts\Activate.ps1` or `. .venv/bin/activate` on POSIX. If PowerShell blocks activation, substitute `.\.venv\Scripts\python` for `python` below.

```sh
docker compose -p incubyte-registration-test -f compose.test.yaml up -d --wait
```

Set the disposable test URL in this terminal. The fixed username and password belong only to the loopback test fixture in `compose.test.yaml`.

```powershell
$env:DATABASE_URL = 'postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test'
```

```sh
export DATABASE_URL='postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test'
```

Run the following on either platform.

```sh
python -m alembic upgrade head
python -m alembic check
python -m pytest -q
docker compose -p incubyte-registration-test -f compose.test.yaml down
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
```

For full-stack Playwright on a machine with Chrome installed, run `python e2e.py --browser chrome`. Alternatively install the managed browser with `node frontend/node_modules/playwright/cli.js install chromium` and run `python e2e.py`. Linux may require Playwright system dependencies. The runner creates its own temporary PostgreSQL container, migrates and seeds it, starts Uvicorn and Vite on 18000 and 15173, and removes the container on exit. Leave these ports free. No running development server or saved accounts are required.

[Executed test report](docs/TEST-REPORT.md) · [Assessment traceability](docs/TRACEABILITY.md) · [CI configuration](.github/workflows/checks.yml)

## Design and trade-offs

```text
React + TypeScript + Tailwind CSS (Vite)
  → React Router / TanStack Query / typed HTTP client
  → FastAPI routes + Pydantic validation + authentication
  → SQLAlchemy Core transactions via psycopg
  → PostgreSQL 17  ←  Alembic migrations
```

One Python application owns authentication, events and bookings. PostgreSQL stores users with unique emails and Argon2id password hashes, events with UUIDs and unique normalized codes, and bookings referencing a user and event. A booking stores quantity, original total, timestamp and status. Foreign keys restrict deletion. Checks constrain roles, prices, seats, quantities and statuses.

- **Inventory.** Booking locks the event with `SELECT FOR UPDATE`, checks the database clock after waiting, then debits seats and inserts the booking in one transaction. Two customers competing for one seat must observe the serialized result. Cancellation locks the event before the booking, rechecks owner, status and start time, then changes status and restores seats together. A second cancellation sees the changed status. Failed writes roll back together.
- **Administration.** Event-first locking also protects seat additions and deletion. Additions count all outstanding confirmed tickets after locking, keeping available seats plus those tickets within 2,147,483,647 so future cancellations fit. Edits omit inventory. Deletion checks all booking history under lock. These choices serialize writes for a popular event and preserve references after cancellation.
- **Money and time.** Python Decimal calculates the total at purchase and PostgreSQL numeric stores it. React uses integer paise for estimates and displays the stored total after confirmation. Event summaries reflect current metadata. Prices use INR. Local event input converts to ISO timestamps and date filters use inclusive UTC dates.
- **Sessions.** FastAPI verifies signed 15-minute JWTs and resolves the current PostgreSQL user and role. Each sign-in owns its query cache and abort signal. Sign-out clears private data. Refresh requires signing in again. The dashboard lists upcoming events only. Independent browsers can show stale counts until a refetch. The server decides whether a mutation succeeds.
- **Development.** Failing behavioral tests preceded missing functionality in separate Red and Green commits. Passing regression tests were retained without forcing failures. PostgreSQL contention tests use independent connections and lock evidence. This is a local assessment application. No sustained-load or production deployment claims are made.

## My AI Usage

### Personal Reflection

Throughout the development of Eventra, I used OpenAI Codex for implementation, automated testing, debugging and code refinement, while ChatGPT assisted with architectural planning and technical reviews.

Rather than generating the entire application through a single prompt, I adopted an incremental Red-Green-Refactor approach. I reviewed development checkpoints, evaluated proposed solutions, examined reported test results and directed the next implementation stages.

One particularly valuable example was the inventory overflow issue identified during the backend audit. Although individual inputs were validated, increasing available seats could exceed the supported total capacity when confirmed bookings were considered. Addressing this issue demonstrated the importance of protecting business invariants rather than relying solely on input validation.

The development process helped me understand the importance of PostgreSQL row-level locking, transaction atomicity, consistent lock ordering, historical price preservation and concurrency testing. On the frontend, it highlighted challenges involving duplicate submissions, session isolation, monetary precision and accessibility.

A key takeaway was that AI-generated code should not be considered correct simply because it compiles or passes existing tests. Automated regression tests, independent database verification and real browser workflows provided stronger evidence of correctness.

In future projects, I would establish business invariants earlier, introduce full-stack integration testing sooner and maintain AI conversation records continuously throughout development.

I view AI as a development collaborator rather than a replacement for engineering judgment. Understanding, evaluating and taking responsibility for the resulting implementation remains essential.


OpenAI Codex assisted with requirements analysis, test design, implementation, refactoring, debugging, browser verification and documentation. The workflow included review checkpoints before implementing approved failing tests. Examples include testing duplicate registration, coordinating PostgreSQL transactions and checking stale inventory in two browser contexts. AI-assisted commits identify Codex in the co-author trailer. ChatGPT was also used for assessment planning. The [history directory](prompts/) is pending final collection.

**Applicant reflection — complete before submission.** Which recommendation did you accept or challenge, and why? Where did reviewing a failing test or a database result change your decision? What did AI speed up, what required extra verification, and what would you do differently?
