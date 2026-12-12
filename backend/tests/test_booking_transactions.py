from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from time import monotonic, sleep
from urllib.parse import quote, urlencode
from uuid import UUID, uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy.exc import DBAPIError

from backend.database import get_engine
from backend.main import app


@pytest.fixture
def db(database_url, monkeypatch):
    schema = "booking_test_" + uuid4().hex
    settings = urlencode({
        "options": f"-csearch_path={schema} -cstatement_timeout=15000 -clock_timeout=12000",
        "connect_timeout": 5,
        "application_name": schema,
    }, quote_via=quote)
    url = f"{database_url}?{settings}"
    with psycopg.connect(database_url, autocommit=True, connect_timeout=5) as setup:
        setup.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            monkeypatch.setenv("DATABASE_URL", url)
            get_engine.cache_clear()
            command.upgrade(Config("alembic.ini"), "head")
            yield url
        finally:
            get_engine().dispose()
            get_engine.cache_clear()
            setup.execute("SET lock_timeout = '5s'")
            setup.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def account(db, name, *, admin=False):
    credentials = {"email": f"{name}@example.com", "password": "Test-only-passphrase1!"}
    with TestClient(app) as client:
        created = client.post("/api/auth/register", json=credentials)
        assert created.status_code == 201, created.text
        user_id = UUID(created.json()["id"])
        if admin:
            with psycopg.connect(db) as connection:
                connection.execute("UPDATE users SET role = 'admin' WHERE id = %s", (user_id,))
        login = client.post("/api/auth/login", json=credentials)
        assert login.status_code == 200
        return user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def customer(db):
    return account(db, "customer")


@pytest.fixture
def admin(db):
    return account(db, "admin", admin=True)[1]


@pytest.fixture
def event(admin):
    details = {
        "event_code": "TXN", "name": "Concert", "venue": "Hall", "category": "music",
        "starts_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "ticket_price": "12.35",
    }
    with TestClient(app) as client:
        created = client.post("/api/events", headers=admin, json={**details, "seats_available": 1})
    assert created.status_code == 201, created.text
    return created.json()["id"], details


def request(method, path, headers, payload):
    with TestClient(app) as client:
        return client.request(method, path, headers=headers, json=payload)


def booking(event_id, customer):
    return partial(request, "POST", f"/api/events/{event_id}/book", customer[1], {"tickets": 1})


@pytest.fixture
def cancel(db, event, customer, admin):
    event_id, _ = event
    added = request("POST", f"/api/events/{event_id}/add-seats", admin, {"seats": 3})
    assert added.status_code == 200, added.text
    created = request("POST", f"/api/events/{event_id}/book", customer[1], {"tickets": 2})
    assert created.status_code == 201, created.text
    assert state(db, event_id) == (
        (2, Decimal("12.35")), [(customer[0], 2, Decimal("24.70"), "confirmed")]
    )
    return partial(request, "POST", f"/api/bookings/{created.json()['id']}/cancel", customer[1], None)


def state(db, event_id):
    with psycopg.connect(db) as connection:
        inventory = connection.execute(
            "SELECT seats_available, ticket_price FROM events WHERE id = %s", (event_id,)
        ).fetchone()
        bookings = connection.execute(
            "SELECT user_id, tickets, total_price, status FROM bookings WHERE event_id = %s",
            (event_id,),
        ).fetchall()
    return inventory, bookings


def wait_until(check, description):
    deadline = monotonic() + 8
    while monotonic() < deadline:
        if check():
            return
        sleep(0.02)
    pytest.fail(f"Timed out waiting for {description}")


def contended_requests(db, event_id, operations, *, wait_for_start=False):
    # Release the coordinator lock on every exit before joining the worker threads.
    with ThreadPoolExecutor(max_workers=len(operations)) as pool:
        with psycopg.connect(db) as gate, psycopg.connect(db, autocommit=True) as observer:
            gate.execute("SELECT id FROM events WHERE id = %s FOR UPDATE", (event_id,)).fetchone()
            if wait_for_start:
                starts_at = observer.execute(
                    "SELECT starts_at FROM events WHERE id = %s", (event_id,)
                ).fetchone()[0]
            gate_pid = gate.info.backend_pid
            futures = []
            for operation in operations:
                futures.append(pool.submit(operation))

                # A second waiter may be queued behind the first, rather than directly
                # behind the coordinator. Count distinct sessions in the blocker chain.
                def all_waiting():
                    count = observer.execute(
                        """
                        WITH RECURSIVE blocked(pid) AS (
                            SELECT %s::integer
                            UNION
                            SELECT a.pid FROM pg_stat_activity a JOIN blocked b
                              ON b.pid = ANY(pg_blocking_pids(a.pid))
                            WHERE a.application_name = current_setting('application_name')
                              AND a.wait_event_type = 'Lock'
                        )
                        SELECT count(*) - 1 FROM blocked
                        """, (gate_pid,),
                    ).fetchone()[0]
                    return count == len(futures)

                wait_until(all_waiting, f"{len(futures)} blocked API session(s)")
            if wait_for_start:
                def event_started():
                    return observer.execute("SELECT clock_timestamp() >= %s", (starts_at,)).fetchone()[0]

                assert not event_started(), "Request must already be waiting before the cutoff"
                wait_until(event_started, "the database clock to reach the event start")
        return [future.result(timeout=16) for future in futures]


def test_two_customers_compete_for_the_last_seat(db, event, customer):
    event_id, _ = event
    other = account(db, "other")
    responses = contended_requests(db, event_id, [booking(event_id, customer), booking(event_id, other)])
    assert sorted(r.status_code for r in responses) == [201, 409]
    winner, loser = (0, 1) if responses[0].status_code == 201 else (1, 0)
    assert responses[loser].json()["detail"] == "Not enough seats available."
    owner = (customer, other)[winner][0]
    assert state(db, event_id) == ((0, Decimal("12.35")), [(owner, 1, Decimal("12.35"), "confirmed")])


def test_booking_before_event_deletion_preserves_confirmed_booking(db, event, customer, admin):
    event_id, _ = event
    delete = partial(request, "DELETE", f"/api/events/{event_id}", admin, None)
    booked, rejected = contended_requests(db, event_id, [booking(event_id, customer), delete])
    assert (booked.status_code, rejected.status_code) == (201, 409)
    assert state(db, event_id) == (
        (0, Decimal("12.35")), [(customer[0], 1, Decimal("12.35"), "confirmed")]
    )


def test_event_deletion_before_booking_leaves_no_orphan(db, event, customer, admin):
    event_id, _ = event
    delete = partial(request, "DELETE", f"/api/events/{event_id}", admin, None)
    deleted, rejected = contended_requests(db, event_id, [delete, booking(event_id, customer)])
    assert (deleted.status_code, rejected.status_code) == (204, 404)
    assert rejected.json()["detail"] == "Event not found."
    assert state(db, event_id) == (None, [])


def test_booking_and_seat_addition_preserve_both_changes(db, event, customer, admin):
    event_id, _ = event
    add = partial(request, "POST", f"/api/events/{event_id}/add-seats", admin, {"seats": 5})
    booked, added = contended_requests(db, event_id, [booking(event_id, customer), add])
    assert (booked.status_code, added.status_code) == (201, 200)
    assert state(db, event_id) == ((5, Decimal("12.35")), [(customer[0], 1, Decimal("12.35"), "confirmed")])


@pytest.mark.parametrize("edit_first", [False, True], ids=["booking-first", "price-edit-first"])
def test_booking_total_matches_serialized_price(db, event, customer, admin, edit_first):
    event_id, details = event
    edit = partial(request, "PUT", f"/api/events/{event_id}", admin, {**details, "ticket_price": "20.10"})
    book = booking(event_id, customer)
    responses = contended_requests(db, event_id, [edit, book] if edit_first else [book, edit])
    edited, booked = responses if edit_first else responses[::-1]
    assert (edited.status_code, booked.status_code) == (200, 201)
    # UPDATE ... RETURNING observes inventory at the edit's own serialization point.
    assert edited.json()["seats_available"] == (1 if edit_first else 0)
    price = Decimal("20.10" if edit_first else "12.35")
    assert state(db, event_id) == ((0, Decimal("20.10")), [(customer[0], 1, price, "confirmed")])


def schedule_imminent_start(db, event_id):
    with psycopg.connect(db) as connection:
        connection.execute(
            "UPDATE events SET starts_at = clock_timestamp() + interval '4 seconds' WHERE id = %s",
            (event_id,),
        )


def test_booking_waiting_across_start_is_rejected(db, event, customer):
    event_id, _ = event
    schedule_imminent_start(db, event_id)
    response, = contended_requests(db, event_id, [booking(event_id, customer)], wait_for_start=True)
    assert response.status_code == 409
    assert response.json()["detail"] == "Event has already started."
    assert state(db, event_id) == ((1, Decimal("12.35")), [])


def test_booking_insert_failure_rolls_back_seat_debit(db, event, customer):
    event_id, _ = event
    with psycopg.connect(db) as connection:
        connection.execute("""
            CREATE FUNCTION verify_debit_then_fail() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF (SELECT seats_available FROM events WHERE id = NEW.event_id) = 0 THEN
                    RAISE EXCEPTION 'test insert failure after debit';
                END IF;
                RAISE EXCEPTION 'seat debit was not observed';
            END $$
        """)
        connection.execute("""
            CREATE TRIGGER inject_booking_failure BEFORE INSERT ON bookings
            FOR EACH ROW EXECUTE FUNCTION verify_debit_then_fail()
        """)
    with pytest.raises(DBAPIError) as failure:
        booking(event_id, customer)()
    assert failure.value.orig.diag.message_primary == "test insert failure after debit"
    assert state(db, event_id) == ((1, Decimal("12.35")), [])


def test_simultaneous_cancellations_restore_tickets_once(db, event, customer, cancel):
    event_id, _ = event
    responses = contended_requests(db, event_id, [cancel, cancel])
    success, conflict = sorted(responses, key=lambda response: response.status_code)
    assert (success.status_code, conflict.status_code) == (200, 409)
    assert conflict.json()["detail"] == "Booking has already been cancelled."
    assert state(db, event_id) == (
        (4, Decimal("12.35")), [(customer[0], 2, Decimal("24.70"), "cancelled")]
    )


def test_cancellation_and_new_booking_preserve_both_changes(db, event, customer, cancel):
    event_id, _ = event
    other = account(db, "other")
    cancelled, booked = contended_requests(db, event_id, [cancel, booking(event_id, other)])
    assert (cancelled.status_code, booked.status_code) == (200, 201)
    inventory, rows = state(db, event_id)
    assert inventory == (3, Decimal("12.35"))
    assert sorted(rows) == sorted([
        (customer[0], 2, Decimal("24.70"), "cancelled"),
        (other[0], 1, Decimal("12.35"), "confirmed"),
    ])


def test_cancellation_and_admin_seat_addition_preserve_both_increments(db, event, customer, admin, cancel):
    event_id, _ = event
    add = partial(request, "POST", f"/api/events/{event_id}/add-seats", admin, {"seats": 5})
    cancelled, added = contended_requests(db, event_id, [cancel, add])
    assert (cancelled.status_code, added.status_code) == (200, 200)
    assert state(db, event_id) == (
        (9, Decimal("12.35")), [(customer[0], 2, Decimal("24.70"), "cancelled")]
    )


def test_cancellation_waiting_across_start_is_rejected(db, event, cancel):
    event_id, _ = event
    schedule_imminent_start(db, event_id)
    before = state(db, event_id)
    response, = contended_requests(db, event_id, [cancel], wait_for_start=True)
    assert response.status_code == 409
    assert response.json()["detail"] == "Event has already started."
    assert state(db, event_id) == before


def test_seat_restoration_failure_rolls_back_cancellation(db, event, cancel):
    event_id, _ = event
    before = state(db, event_id)
    with psycopg.connect(db) as connection:
        connection.execute("""
            CREATE FUNCTION verify_cancellation_then_fail() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM bookings WHERE event_id = NEW.id AND status = 'cancelled'
                      AND tickets = NEW.seats_available - OLD.seats_available
                ) THEN
                    RAISE EXCEPTION 'test restoration failure after cancellation';
                END IF;
                RAISE EXCEPTION 'expected cancellation and seat increment were not observed';
            END $$
        """)
        connection.execute("""
            CREATE TRIGGER inject_restoration_failure BEFORE UPDATE OF seats_available ON events
            FOR EACH ROW EXECUTE FUNCTION verify_cancellation_then_fail()
        """)
    with pytest.raises(DBAPIError) as failure:
        cancel()
    assert failure.value.orig.diag.message_primary == "test restoration failure after cancellation"
    assert state(db, event_id) == before
