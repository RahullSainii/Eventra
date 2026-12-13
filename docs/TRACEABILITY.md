# Assessment traceability

Reviewed against all four pages of the Incubyte Event Ticket Booking System kata. The application requirements are implemented. Submission evidence is still being collected. See [observed results](TEST-REPORT.md) for counts, exclusions and browser limitations.

## Page 1 and page 2 — API and business rules

The API uses Python, FastAPI, SQLAlchemy Core and PostgreSQL. The test references below point to [registration](../backend/tests/test_registration.py), [login](../backend/tests/test_login.py), [protected access](../backend/tests/test_protected_access.py), [event and booking integration](../backend/tests/test_events.py) and [transaction tests](../backend/tests/test_booking_transactions.py). All ran against PostgreSQL. The browser scenarios are in [workflows.spec.mjs](../frontend/e2e/workflows.spec.mjs).

| Mandatory operation | Implementation and test evidence |
|---|---|
| `POST /api/auth/register` | Registration tests check persisted Argon2id hashes, case-insensitive duplicates, blank input and attempted role escalation. Browser customers register through the form. |
| `POST /api/auth/login` | Login tests cover valid credentials, identical rejection of unknown users and bad passwords, token signature and claims. Protected-access tests exercise missing, expired, malformed and invalid tokens and deleted accounts. |
| `POST /api/events` | Administrator dependency and validated creation. Integration tests independently read the UUID, code, name, venue, category, timestamp, price and seat count. Duplicate codes with changed casing preserve the original. Anonymous and customer requests fail. |
| `GET /api/events` | Authenticated list excludes past events and includes sold-out events. The list tests also check anonymous rejection. |
| `GET /api/events/search` | Integration tests exercise partial name and venue, exact category, inclusive UTC dates and decimal prices, combined filters, reversed ranges, empty matches and authentication. |
| `PUT /api/events/:id` | Admin-only metadata replacement. Tests check retained identity, own code, conflicts with another code, unchanged inventory, rejected inventory input, access denial and missing events. |
| `DELETE /api/events/:id` | Tests verify administrator deletion and absence from listing and search. Confirmed and cancelled history both block deletion by project policy. Transaction tests cover both orders against new bookings. |
| `POST /api/events/:id/book` | Tests reject non-integer, boolean, zero, negative, excessive and sold-out requests without mutation. Only future events can be booked. Exact remaining capacity succeeds. Owner comes from authentication. PostgreSQL records user, event, quantity, timestamp, confirmed status and price at booking multiplied by quantity. Tests verify atomic seat debit and price preservation. |
| `POST /api/events/:id/add-seats` | Admin-only positive integer increments. Integration tests cover reopened inventory, capacity with outstanding confirmed tickets, cancelled exclusions and the exact limit. Contention tests verify updates alongside bookings and cancellations. |
| `GET /api/bookings/me` | Account-filtered joined query. Tests cover empty results, owner isolation, event summary, timestamp, quantity, stored price, status and anonymous rejection. Browser tests cover changing accounts and repricing. |
| `POST /api/bookings/:id/cancel` | Tests cover owner-only cancellation, non-owner administrators, authentication, missing records, the event cutoff and repeated attempts. Successful cancellation preserves history and restores exactly the original quantity once. |

Additional `GET /api/auth/me` resolves the current account for the SPA. The [database](../backend/database.py) and [migrations](../backend/migrations/) enforce primary keys, unique normalized identifiers, restrictive references and validity checks. Booking and cancellation use event-first locks, database time after waiting, and one transaction per operation. Controlled insert and seat-restoration failures verified rollback. The capacity rule, preserving events with history and separating seat adjustments from metadata are project decisions.

## Page 2 — customer and administrator SPA

| Requirement | Evidence |
|---|---|
| HTML5, React, Tailwind and CSS | [Vite application](../frontend/src/main.tsx), [shared styles](../frontend/src/styles.css), TypeScript build and [screenshots](screenshots/) |
| Sign-up, sign-in, session and administrator navigation | [App tests](../frontend/src/App.test.tsx), protected navigation and account-switching browser workflow |
| Browse and search upcoming events | [Catalogue tests](../frontend/src/features/events/Events.test.tsx) cover combined filters, clearing results and disabling sold-out and started events |
| Quantity selection, booking, My Bookings and eligible cancellations | [Booking tests](../frontend/src/features/bookings/Bookings.test.tsx), two-ticket browser lifecycle, stale last-seat recovery and history checks |
| Administrator create, update, add seats and delete | [Administration tests](../frontend/src/features/admin/Admin.test.tsx) and administrator browser lifecycle including deletion conflicts |
| Responsive and accessible interaction | Chrome review at 320, 390, 820 and 1366 px, keyboard probes and desktop axe-core scans. See [limitations](TEST-REPORT.md). |

## Pages 2–4 — process, integrity and submission

- **TDD and maintainability.** The history starts with registration Red `e7bef2f` and Green `428312d`. Examples include booking `e8a1402` → `bc29144`, capacity `91fb1f6` → `9c7a926` and dashboard `2679c3d` → `8ae09e7`. Regression coverage was added separately for existing behavior. Shared query, authentication and dialog components reduce duplication. The new end-to-end suite exercises existing functionality.
- **Provenance.** One Git root, dated 11 December 2026 at 00:10:09 IST. The local assessment PDF creation timestamp was 10 December at 22:53:14 IST. This supports the chronology. Local timestamps alone cannot establish the exact receipt time, independent authorship or absence of backdating. No history was rewritten for this review.
- **Security.** The server verifies JWT signature, issuer, audience, subject and expiry, reads roles from PostgreSQL and enforces ownership. SQLAlchemy binds values. The browser keeps tokens in memory and isolates private caches per session. The review checked tracked paths, common token and key patterns and local development secret values. The fixed test-only database password is public fixture data. No live credential was identified in reviewed Git objects. This is a targeted review. It cannot exclude all sensitive data, particularly inside opaque native history fields. Git author metadata remains in the bundle.
- **Documentation.** [README](../README.md) contains architecture, setup, demo data, safe local promotion, tests, screenshots and My AI Usage. Applicant reflection is pending. [Test report](TEST-REPORT.md) includes actual results. Asset sources and licenses are listed in [development notes](../DEVELOPMENT.md).
- **AI evidence.** Commit messages were checked for the Codex trailer following two empty lines. Seven completed native JSONL copies and five original pasted requests are in [prompts](../prompts/). Redactions in copies replace local path prefixes and the Git author's name and email. Source files remain unchanged. Active session `01a2613d` and resumed-session companion `01a26db5` still need final capture. Recheck all session lengths and any additional sessions after development ends. The separate ChatGPT planning conversation still needs a complete original export or permitted share link. Prepare to discuss AI decisions in the interview.
- **Delivery.** A private Git bundle limits exposure of histories and author metadata. The current bundle is provisional. After adding the reflection and remaining evidence, commit all intended files, recreate the bundle with `git bundle create <full-name>.bundle --all` using the applicant's actual name and verify it with `git bundle verify <full-name>.bundle`. Submit only after final privacy review and authorization. Public GitHub is the alternative. Live deployment is optional and was skipped.
