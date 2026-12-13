# Eventra verification • 12 December 2026

Tested application and runner at `35e0f52` using Windows, Python 3.12, Node 24.11.1, npm 11.19.1, PostgreSQL 17 in Docker and headless Chrome. Source was unpacked with `git archive` into a fresh directory, without local secrets, a virtual environment or node_modules. The [README](../README.md) lists prerequisites and commands.

**154 distinct automated tests passed** across 107 backend tests, 42 frontend tests and five Playwright workflows. The count excludes reruns and temporary review probes.

| Check | Observed outcome |
|---|---|
| Fresh venv, pip requirements plus coverage, npm ci | Installed, 279 npm packages added |
| Alembic upgrade head and check | No new upgrade operations detected |
| Pytest with PostgreSQL | 107 passed in 60.06 s, one warning |
| Vitest with React Testing Library | 42 passed in 5 files in 8.22 s |
| TypeScript strict check and ESLint | Both exited successfully |
| Vite production build | 1,771 modules, 3.44 s, JS 331.92 kB (104.60 kB gzip) |
| Playwright, Chrome, committed suite | 5 passed in 20.2 s, then the same 5 passed in 25.8 s from the clean copy |

The exported copy ran the suites with the original test configuration. For a separate development setup check, the running development stack occupied the defaults. Only in the temporary copy, the database port was changed to 15433 and the Compose project isolated. Setup generated local secrets, applied migrations and seeded 15 upcoming events. A Uvicorn process on 18007 served registration, login and role checks. A first verification script called HTTPX Headers.update incorrectly. After correcting that script a new account was verified as a customer and promoted by UUID, with the same token resolving the new role. The temporary development volume was removed. The E2E runner started actual React and FastAPI servers with an independent temporary PostgreSQL container for each run.

## Backend coverage and transactions

After preparing the backend test database as in the README, the clean environment ran the following commands with coverage.py 7.18.0.

```sh
python -m coverage run --branch --source=backend --omit="*/tests/*,*/migrations/*" -m pytest -q --tb=short --junitxml=backend-results.xml
python -m coverage report -m
python -m coverage json -o coverage.json
```

[Machine-generated coverage](coverage.json) reports 302/312 statements (96.79%), 60/68 branches (88.24%) and 95.26% combined. Exclusions are tests and migration scripts. Missing paths include defensive database error handling, a missing event on addition and invalid signing configuration. No frontend coverage percentage was measured.

[Transaction tests](../backend/tests/test_booking_transactions.py) use independent PostgreSQL connections, bounded lock waits and database activity evidence. The passing backend total includes last-seat contention, both booking/deletion orders, competing seat additions, price serialization, duplicate cancellations, cancellation alongside booking, and requests waiting across event start. Isolated database failures verify rollback after inventory debit and after cancellation status change.

## Browser evidence

The five [permanent workflows](../frontend/e2e/workflows.spec.mjs) cover customer search and two-ticket cancellation, administrator CRUD and sold-out reopening, price history and deletion conflicts, stale last-seat recovery, and route and account isolation. A stale request displayed insufficient inventory and refreshed to a disabled sold-out button. Repeat runs are not additional tests.

A separate temporary Chrome review exercised login, registration, empty bookings, discovery, expanded filters with validation, booking and confirmation, ticket history, cancellation, administration, creation, editing, seat addition, deletion and conflict. Document widths matched 1366, 820, 390 and 320 px. The mobile ticket's decorative perforation extends beyond its container. A follow-up at 320 px found no child content outside the ticket. No functional clipping was reproduced. Tab showed a focus outline. Keyboard opening, Tab traversal, Escape and focus restoration were checked on the booking dialog. A controlled intercepted request showed loading, a visible error and successful retry against the real API.

A temporary axe-core scan reported no violations across 15 desktop states. It included automated contrast and labeling checks. This limited review did not include screen-reader testing or establish WCAG conformance.

## Limits and warnings

- Firefox failed before test execution on this host. A standalone launch returned `spawn UNKNOWN`. The WebKit launch probe also failed. Only Chrome has a passing browser result.
- Pytest emitted a Starlette TestClient warning about future HTTPX compatibility. npm warned about the esbuild install-script policy. Playwright logged a NO_COLOR and FORCE_COLOR conflict. The build and Chrome runs completed.
- No sustained-load, comprehensive security or physical-device testing. The workflow in GitHub Actions has local equivalents verified here. No hosted run or POSIX installation was observed.
