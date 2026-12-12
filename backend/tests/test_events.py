from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def admin_client(database_url):
    credentials = {
        "email": f"organizer-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        with psycopg.connect(database_url) as connection:
            promoted = connection.execute(
                "UPDATE users SET role = 'admin' WHERE id = %s", (registered.json()["id"],)
            )
            assert promoted.rowcount == 1
        login = client.post("/api/auth/login", json=credentials)
        assert login.status_code == 200
        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield client


@pytest.fixture
def event():
    starts_at = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=30)
    return {
        "event_code": f"CONF-{uuid4().hex[:12].upper()}",
        "name": "Software Craft Conference",
        "venue": "City Hall",
        "category": "conference",
        "starts_at": starts_at.isoformat(),
        "ticket_price": "49.95",
        "seats_available": 80,
    }


def test_authenticated_admin_can_create_event(database_url, admin_client, event):
    starts_at = datetime.fromisoformat(event["starts_at"])
    response = admin_client.post("/api/events", json=event)

    assert response.status_code == 201, response.text
    created = response.json()
    assert created["id"]
    for field in ("event_code", "name", "venue", "category", "seats_available"):
        assert created[field] == event[field]
    assert datetime.fromisoformat(created["starts_at"]) == starts_at
    assert Decimal(str(created["ticket_price"])) == Decimal(event["ticket_price"])

    with psycopg.connect(database_url) as connection:
        stored = connection.execute(
            "SELECT event_code, name, venue, category, starts_at, ticket_price, seats_available "
            "FROM events WHERE id = %s",
            (created["id"],),
        ).fetchone()
    assert stored == (
        event["event_code"], event["name"], event["venue"], event["category"],
        starts_at, Decimal(event["ticket_price"]), event["seats_available"],
    )


def test_duplicate_event_code_with_different_casing_preserves_original(database_url, admin_client, event):
    created = admin_client.post("/api/events", json=event)
    assert created.status_code == 201, created.text

    lookup = "SELECT * FROM events WHERE lower(event_code) = lower(%s)"
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as connection:
        original = connection.execute(lookup, (event["event_code"],)).fetchall()
    assert len(original) == 1
    assert str(original[0]["id"]) == created.json()["id"]

    duplicate = {
        "event_code": event["event_code"].lower(),
        "name": "Evening Concert",
        "venue": "Town Theatre",
        "category": "concert",
        "starts_at": (datetime.fromisoformat(event["starts_at"]) + timedelta(days=1)).isoformat(),
        "ticket_price": "25.00",
        "seats_available": 20,
    }
    rejected = admin_client.post("/api/events", json=duplicate)
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["detail"] == "Event code already exists."

    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as connection:
        after = connection.execute(lookup, (event["event_code"],)).fetchall()
    assert after == original


@pytest.fixture
def customer_email():
    return f"customer-{uuid4().hex}@example.com"


@contextmanager
def signed_in_customer(customer_email):
    credentials = {
        "email": customer_email,
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        login = client.post("/api/auth/login", json=credentials)
        assert login.status_code == 200

        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield client


@pytest.fixture
def customer_client(customer_email):
    with signed_in_customer(customer_email) as client:
        yield client


def test_authenticated_customer_cannot_create_event(database_url, event, customer_client):
    response = customer_client.post("/api/events", json=event)

    assert response.status_code == 403, response.text
    assert_no_event_with_code(database_url, event["event_code"])


def test_create_event_without_bearer_token_returns_unauthorized(database_url, event):
    with TestClient(app) as client:
        response = client.post("/api/events", json=event)

    assert response.status_code == 401, response.text
    assert_no_event_with_code(database_url, event["event_code"])


def assert_no_event_with_code(database_url, event_code):
    with psycopg.connect(database_url) as connection:
        stored = connection.execute(
            "SELECT id FROM events WHERE lower(event_code) = lower(%s)", (event_code,)
        ).fetchone()
    assert stored is None


def test_customer_sees_upcoming_events_including_sold_out_but_excludes_past_events(
    admin_client, customer_client, event
):
    code = event["event_code"]
    sold_out = {**event, "event_code": f"{code}-FULL", "seats_available": 0}
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    past = {**event, "event_code": f"{code}-PAST", "starts_at": yesterday.isoformat()}

    for payload in (event, sold_out, past):
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get("/api/events")
    assert response.status_code == 200, response.text
    listed = {item["event_code"]: item for item in response.json()}
    assert code in listed
    assert listed[sold_out["event_code"]]["seats_available"] == 0
    assert past["event_code"] not in listed


def test_list_events_without_bearer_token_returns_only_authentication_error(admin_client, event):
    created = admin_client.post("/api/events", json=event)
    assert created.status_code == 201, created.text

    with TestClient(app) as anonymous_client:
        response = anonymous_client.get("/api/events")

    assert response.status_code == 401, response.text
    assert response.json() == {"detail": "Not authenticated"}


def test_event_search_requires_authentication():
    with TestClient(app) as client:
        response = client.get("/api/events/search", params={"name": "Conference"})
    assert response.status_code == 401, response.text


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        ({"date_from": "2030-01-02", "date_to": "2030-01-01"}, "date_from must be on or before date_to."),
        ({"min_price": "10.01", "max_price": "10.00"}, "min_price must be less than or equal to max_price."),
    ],
    ids=["dates", "prices"],
)
def test_event_search_rejects_reversed_ranges(customer_client, params, detail):
    response = customer_client.get("/api/events/search", params=params)
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == detail


def test_event_search_returns_empty_list_for_no_matches(customer_client, existing_event):
    response = customer_client.get("/api/events/search", params={"name": f"Missing-{uuid4().hex}"})
    assert response.status_code == 200, response.text
    assert response.json() == []


@pytest.mark.parametrize("field", ["name", "venue"])
def test_customer_searches_upcoming_events_by_one_case_insensitive_partial_field(
    admin_client, customer_client, event, field
):
    code = event["event_code"]
    fragment = f"Craft {uuid4().hex}"
    matching = {**event, field: f"Summer {fragment} Workshop"}
    past = {
        **matching,
        "event_code": f"{code}-PAST",
        "starts_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
    }
    unrelated = {**event, "event_code": f"{code}-OTHER"}
    for payload in (matching, past, unrelated):
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get("/api/events/search", params={field: fragment.swapcase()})

    assert response.status_code == 200, response.text
    assert [item["event_code"] for item in response.json()] == [code]


@pytest.fixture
def existing_event(admin_client, event):
    created = admin_client.post("/api/events", json=event)
    assert created.status_code == 201, created.text
    return created.json()


@pytest.fixture
def updated_details(event):
    details = {key: value for key, value in event.items() if key != "seats_available"}
    return {**details, "name": "Revised Conference", "venue": "Main Auditorium", "ticket_price": "39.95"}


def stored_event(database_url, event_id):
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as connection:
        return connection.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()


@pytest.fixture
def confirmed_booking(customer_client, existing_event):
    booked = customer_client.post(f"/api/events/{existing_event['id']}/book", json={"tickets": 3})
    assert booked.status_code == 201, booked.text
    return booked.json()


def cancellation_state(database_url, booking):
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as connection:
        event = connection.execute("SELECT * FROM events WHERE id = %s", (booking["event_id"],)).fetchone()
        row = connection.execute("SELECT * FROM bookings WHERE id = %s", (booking["id"],)).fetchone()
    assert event is not None and row is not None
    return event, row


def test_delete_event_without_history_removes_it_from_database_listing_and_search(
    database_url, admin_client, customer_client, existing_event
):
    event_id = existing_event["id"]

    def visible_in_listing_and_search():
        results = (
            customer_client.get("/api/events"),
            customer_client.get("/api/events/search", params={"name": existing_event["name"]}),
        )
        for result in results:
            assert result.status_code == 200, result.text
        return tuple(any(row["id"] == event_id for row in result.json()) for result in results)

    assert visible_in_listing_and_search() == (True, True)
    response = admin_client.delete(f"/api/events/{event_id}")
    assert response.status_code == 204, response.text
    assert response.content == b""
    assert stored_event(database_url, event_id) is None
    assert visible_in_listing_and_search() == (False, False)


@pytest.mark.parametrize("booking_status", ["confirmed", "cancelled"])
def test_delete_event_preserves_booking_history(
    database_url, admin_client, customer_client, confirmed_booking, booking_status
):
    booking_id = confirmed_booking["id"]
    event_id = confirmed_booking["event_id"]
    if booking_status == "cancelled":
        cancelled = customer_client.post(f"/api/bookings/{booking_id}/cancel")
        assert cancelled.status_code == 200, cancelled.text
    before = cancellation_state(database_url, confirmed_booking)
    assert before[1]["status"] == booking_status

    response = admin_client.delete(f"/api/events/{event_id}")
    assert cancellation_state(database_url, confirmed_booking) == before
    history = customer_client.get("/api/bookings/me")
    assert history.status_code == 200, history.text
    entry, = history.json()
    assert (entry["id"], entry["event"]["id"], entry["status"]) == (booking_id, event_id, booking_status)
    assert response.status_code == 409, response.text


@pytest.mark.parametrize(("caller", "expected_status"), [("customer", 403), ("anonymous", 401)])
def test_delete_event_requires_admin(database_url, existing_event, customer_email, caller, expected_status):
    event_id = existing_event["id"]
    before = stored_event(database_url, event_id)
    assert before is not None
    session = signed_in_customer(customer_email) if caller == "customer" else TestClient(app)
    with session as client:
        response = client.delete(f"/api/events/{event_id}")
    assert stored_event(database_url, event_id) == before
    assert response.status_code == expected_status, response.text


def test_delete_event_unknown_id_returns_404(admin_client):
    response = admin_client.delete(f"/api/events/{uuid4()}")
    assert response.status_code == 404, response.text
    assert response.json() == {"detail": "Event not found."}


def test_cancel_booking_restores_seats_preserves_history_and_updates_my_bookings(
    database_url, customer_client, confirmed_booking
):
    event, booking = cancellation_state(database_url, confirmed_booking)
    assert booking["status"] == "confirmed"
    response = customer_client.post(f"/api/bookings/{booking['id']}/cancel")
    assert response.status_code == 200, response.text
    assert cancellation_state(database_url, confirmed_booking) == (
        {**event, "seats_available": event["seats_available"] + booking["tickets"]},
        {**booking, "status": "cancelled"},
    )
    history = customer_client.get("/api/bookings/me")
    assert history.status_code == 200, history.text
    entry, = history.json()
    assert (entry["id"], entry["status"]) == (str(booking["id"]), "cancelled")


def test_cancel_booking_twice_does_not_restore_seats_twice(database_url, customer_client, confirmed_booking):
    path = f"/api/bookings/{confirmed_booking['id']}/cancel"
    first = customer_client.post(path)
    assert first.status_code == 200, first.text
    after_first = cancellation_state(database_url, confirmed_booking)
    second = customer_client.post(path)
    assert cancellation_state(database_url, confirmed_booking) == after_first
    assert second.status_code == 409, second.text


@pytest.mark.parametrize(("caller", "expected_status"), [("other-customer", 403), ("anonymous", 401)])
def test_cancel_booking_requires_owner(database_url, confirmed_booking, caller, expected_status):
    before = cancellation_state(database_url, confirmed_booking)
    session = signed_in_customer(f"other-{uuid4().hex}@example.com") if caller == "other-customer" else TestClient(app)
    with session as client:
        response = client.post(f"/api/bookings/{confirmed_booking['id']}/cancel")
    assert cancellation_state(database_url, confirmed_booking) == before
    assert response.status_code == expected_status, response.text


def test_cancel_booking_after_event_start_preserves_booking_and_inventory(
    database_url, customer_client, confirmed_booking
):
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "UPDATE events SET starts_at = clock_timestamp() - interval '1 second' WHERE id = %s",
            (confirmed_booking["event_id"],),
        )
    before = cancellation_state(database_url, confirmed_booking)
    assert before[1]["status"] == "confirmed"
    response = customer_client.post(f"/api/bookings/{confirmed_booking['id']}/cancel")
    assert cancellation_state(database_url, confirmed_booking) == before
    assert response.status_code == 409, response.text


def test_cancel_booking_unknown_id_returns_404(customer_client):
    response = customer_client.post(f"/api/bookings/{uuid4()}/cancel")
    assert response.status_code == 404, response.text
    assert response.json() == {"detail": "Booking not found."}


def test_cancel_booking_denies_non_owner_admin(database_url, confirmed_booking, admin_client):
    before = cancellation_state(database_url, confirmed_booking)
    response = admin_client.post(f"/api/bookings/{confirmed_booking['id']}/cancel")
    assert response.status_code == 403, response.text
    assert cancellation_state(database_url, confirmed_booking) == before


def test_my_bookings_lists_all_and_only_the_customers_bookings(customer_client, existing_event):
    path = f"/api/events/{existing_event['id']}/book"
    own = {}
    for tickets in (1, 2):
        booked = customer_client.post(path, json={"tickets": tickets})
        assert booked.status_code == 201, booked.text
        own[booked.json()["id"]] = booked.json()
    with signed_in_customer(f"other-{uuid4().hex}@example.com") as other:
        other_booking = other.post(path, json={"tickets": 3})
        assert other_booking.status_code == 201, other_booking.text

    response = customer_client.get("/api/bookings/me")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert sorted(row["id"] for row in rows) == sorted(own)
    for row in rows:
        booking = own[row["id"]]
        assert set(row) == {"id", "event", "tickets", "total_price", "booked_at", "status"}
        assert row["event"] == {
            key: existing_event[key] for key in ("id", "event_code", "name", "venue", "starts_at")
        }
        assert row["tickets"] == booking["tickets"]
        assert Decimal(row["total_price"]) == Decimal(existing_event["ticket_price"]) * row["tickets"]
        assert datetime.fromisoformat(row["booked_at"]) == datetime.fromisoformat(booking["booked_at"])
        assert row["status"] == "confirmed"


def test_my_bookings_returns_booking_time_total_after_price_edit(
    admin_client, customer_client, existing_event, event
):
    event_path = f"/api/events/{existing_event['id']}"
    booked = customer_client.post(f"{event_path}/book", json={"tickets": 2})
    assert booked.status_code == 201, booked.text
    original_total = Decimal(event["ticket_price"]) * 2
    details = {key: value for key, value in event.items() if key != "seats_available"}
    edited = admin_client.put(event_path, json={**details, "ticket_price": "75.25"})
    assert edited.status_code == 200, edited.text
    assert Decimal(edited.json()["ticket_price"]) == Decimal("75.25")

    response = customer_client.get("/api/bookings/me")
    assert response.status_code == 200, response.text
    row, = response.json()
    assert row["id"] == booked.json()["id"]
    assert Decimal(row["total_price"]) == original_total


def test_my_bookings_returns_empty_list_for_new_customer(customer_client):
    response = customer_client.get("/api/bookings/me")
    assert response.status_code == 200, response.text
    assert response.json() == []


def test_my_bookings_requires_authentication():
    with TestClient(app) as anonymous:
        response = anonymous.get("/api/bookings/me")
    assert response.status_code == 401, response.text


def test_my_bookings_orders_past_event_history_including_cancelled_rows(
    database_url, customer_client, existing_event
):
    event_id = existing_event["id"]
    ids = []
    for _ in range(3):
        booked = customer_client.post(f"/api/events/{event_id}/book", json={"tickets": 1})
        assert booked.status_code == 201, booked.text
        ids.append(booked.json()["id"])

    # Seed historical states and an exact timestamp tie independently of cancellation.
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "UPDATE bookings SET booked_at = now() - interval '3 days' WHERE event_id = %s",
            (event_id,),
        )
        connection.execute(
            "UPDATE bookings SET booked_at = now() - interval '2 days', status = 'cancelled' "
            "WHERE id = %s", (ids[0],),
        )
        connection.execute(
            "UPDATE events SET starts_at = now() - interval '1 day' WHERE id = %s", (event_id,),
        )

    response = customer_client.get("/api/bookings/me")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["id"] for row in rows] == [ids[0], *sorted(ids[1:], reverse=True)]
    assert [row["status"] for row in rows] == ["cancelled", "confirmed", "confirmed"]


def test_book_two_tickets_persists_confirmed_booking_and_reduces_availability(
    database_url, existing_event, customer_client, customer_email
):
    event_id = existing_event["id"]
    before = stored_event(database_url, event_id)
    expected_total = before["ticket_price"] * 2

    response = customer_client.post(f"/api/events/{event_id}/book", json={"tickets": 2})
    assert response.status_code == 201, response.text

    with psycopg.connect(database_url) as connection:
        remaining = connection.execute(
            "SELECT seats_available FROM events WHERE id = %s", (event_id,)
        ).fetchone()
        bookings = connection.execute(
            "SELECT u.email, b.tickets, b.total_price, b.status, b.booked_at "
            "FROM bookings b JOIN users u ON u.id = b.user_id WHERE b.event_id = %s",
            (event_id,),
        ).fetchall()

    assert remaining == (before["seats_available"] - 2,)
    assert len(bookings) == 1
    email, tickets, total, status, booked_at = bookings[0]
    assert (email, tickets, total, status) == (customer_email, 2, expected_total, "confirmed")
    assert isinstance(booked_at, datetime) and booked_at.utcoffset() is not None


def assert_booking_rejected_without_write(database_url, client, event, payload, expected_status):
    event_id = event["id"]
    response = client.post(f"/api/events/{event_id}/book", json=payload)
    with psycopg.connect(database_url) as connection:
        state = connection.execute(
            "SELECT seats_available, (SELECT count(*) FROM bookings WHERE event_id = events.id) "
            "FROM events WHERE id = %s", (event_id,)
        ).fetchone()
    assert state == (event["seats_available"], 0)
    assert response.status_code == expected_status, response.text
    return response


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True, "2"],
                         ids=["zero", "negative", "fractional", "boolean", "string"])
def test_booking_rejects_invalid_ticket_quantity(database_url, customer_client, existing_event, quantity):
    response = assert_booking_rejected_without_write(
        database_url, customer_client, existing_event, {"tickets": quantity}, 422
    )
    assert any(error["loc"] == ["body", "tickets"] for error in response.json()["detail"])


def test_booking_rejects_client_supplied_owner(database_url, customer_client, existing_event):
    response = assert_booking_rejected_without_write(
        database_url, customer_client, existing_event, {"tickets": 1, "user_id": str(uuid4())}, 422
    )
    assert any(error["loc"] == ["body", "user_id"] for error in response.json()["detail"])


def test_booking_requires_authentication(database_url, existing_event):
    with TestClient(app) as anonymous:
        assert_booking_rejected_without_write(database_url, anonymous, existing_event, {"tickets": 1}, 401)


def test_booking_nonexistent_event_returns_404(customer_client):
    response = customer_client.post(f"/api/events/{uuid4()}/book", json={"tickets": 1})
    assert response.status_code == 404
    assert response.json() == {"detail": "Event not found."}


@pytest.mark.parametrize(
    ("days_from_now", "available", "requested", "detail"),
    [
        (-1, 5, 1, "Event has already started."),
        (1, 2, 3, "Not enough seats available."),
        (1, 0, 1, "Not enough seats available."),
    ],
    ids=["started", "over-capacity", "sold-out"],
)
def test_booking_rejects_ineligible_event(
    database_url, admin_client, customer_client, event, days_from_now, available, requested, detail
):
    starts_at = datetime.now(timezone.utc) + timedelta(days=days_from_now)
    created = admin_client.post(
        "/api/events", json={**event, "starts_at": starts_at.isoformat(), "seats_available": available}
    )
    assert created.status_code == 201, created.text
    response = assert_booking_rejected_without_write(
        database_url, customer_client, created.json(), {"tickets": requested}, 409
    )
    assert response.json()["detail"] == detail


def test_booking_exactly_remaining_tickets(database_url, customer_client, existing_event):
    event_id = existing_event["id"]
    remaining = existing_event["seats_available"]
    response = customer_client.post(f"/api/events/{event_id}/book", json={"tickets": remaining})
    assert response.status_code == 201, response.text
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            "SELECT e.seats_available, b.tickets, b.status FROM events e "
            "JOIN bookings b ON b.event_id = e.id WHERE e.id = %s", (event_id,)
        ).fetchall()
    assert rows == [(0, remaining, "confirmed")]


def test_booking_total_survives_event_price_update(database_url, admin_client, customer_client, existing_event, event):
    event_id = existing_event["id"]
    original_total = Decimal(event["ticket_price"]) * 2
    booked = customer_client.post(f"/api/events/{event_id}/book", json={"tickets": 2})
    assert booked.status_code == 201, booked.text
    assert Decimal(booked.json()["total_price"]) == original_total

    details = {key: value for key, value in event.items() if key != "seats_available"}
    updated = admin_client.put(f"/api/events/{event_id}", json={**details, "ticket_price": "75.25"})
    assert updated.status_code == 200, updated.text
    with psycopg.connect(database_url) as connection:
        prices = connection.execute(
            "SELECT e.ticket_price, b.total_price FROM bookings b "
            "JOIN events e ON e.id = b.event_id WHERE b.id = %s AND e.id = %s",
            (booked.json()["id"], event_id),
        ).fetchone()
    assert prices == (Decimal("75.25"), original_total)


MAX_CAPACITY = 2_147_483_647


@pytest.fixture
def last_seat_booking(admin_client, customer_client, event):
    created = admin_client.post("/api/events", json={**event, "seats_available": 1})
    assert created.status_code == 201, created.text
    booked = customer_client.post(f"/api/events/{created.json()['id']}/book", json={"tickets": 1})
    assert booked.status_code == 201, booked.text
    return booked.json()


@pytest.mark.parametrize(
    ("addition", "expected_status", "available"),
    [
        pytest.param(MAX_CAPACITY, 422, 0, id="exceeds-limit"),
        pytest.param(MAX_CAPACITY - 1, 200, MAX_CAPACITY - 1, id="exact-limit"),
    ],
)
def test_add_seats_reserves_capacity_for_cancellation(
    database_url, admin_client, customer_client, last_seat_booking, addition, expected_status, available
):
    event, booking = cancellation_state(database_url, last_seat_booking)
    assert event["seats_available"] == 0
    assert (booking["status"], booking["tickets"]) == ("confirmed", 1)

    response = admin_client.post(f"/api/events/{event['id']}/add-seats", json={"seats": addition})
    after_addition = cancellation_state(database_url, last_seat_booking)
    assert response.status_code == expected_status, response.text
    if expected_status == 422:
        detail = response.json()["detail"].lower()
        assert "capacity" in detail and "limit" in detail
    assert after_addition == ({**event, "seats_available": available}, booking)

    cancelled = customer_client.post(f"/api/bookings/{booking['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancellation_state(database_url, last_seat_booking) == (
        {**event, "seats_available": available + 1},
        {**booking, "status": "cancelled"},
    )


def test_add_seats_excludes_cancelled_tickets_from_capacity(
    database_url, admin_client, customer_client, last_seat_booking
):
    cancelled = customer_client.post(f"/api/bookings/{last_seat_booking['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    event, booking = cancellation_state(database_url, last_seat_booking)
    assert event["seats_available"] == 1
    assert booking["status"] == "cancelled"

    response = admin_client.post(f"/api/events/{event['id']}/add-seats", json={"seats": MAX_CAPACITY - 1})
    assert response.status_code == 200, response.text
    assert cancellation_state(database_url, last_seat_booking) == (
        {**event, "seats_available": MAX_CAPACITY}, booking
    )


@pytest.mark.parametrize("initial", [2, 0], ids=["increment", "reopen-sold-out"])
def test_add_seats_increases_availability(database_url, admin_client, event, initial):
    created = admin_client.post("/api/events", json={**event, "seats_available": initial})
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    before = stored_event(database_url, event_id)
    assert before["seats_available"] == initial

    response = admin_client.post(f"/api/events/{event_id}/add-seats", json={"seats": 5})
    assert response.status_code == 200, response.text
    assert stored_event(database_url, event_id) == {**before, "seats_available": initial + 5}


@pytest.mark.parametrize(
    "payload",
    [{}, {"seats": 0}, {"seats": -1}, {"seats": 1.5}, {"seats": True}, {"seats": "5"}],
    ids=["missing", "zero", "negative", "fractional", "boolean", "numeric-string"],
)
def test_add_seats_rejects_invalid_counts(database_url, admin_client, existing_event, payload):
    event_id = existing_event["id"]
    before = stored_event(database_url, event_id)
    response = admin_client.post(f"/api/events/{event_id}/add-seats", json=payload)
    assert stored_event(database_url, event_id) == before
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("expected_status", [403, 401], ids=["customer", "anonymous"])
def test_add_seats_requires_admin(database_url, customer_client, existing_event, expected_status):
    event_id = existing_event["id"]
    before = stored_event(database_url, event_id)
    with TestClient(app) as anonymous_client:
        client = customer_client if expected_status == 403 else anonymous_client
        response = client.post(f"/api/events/{event_id}/add-seats", json={"seats": 5})
    assert stored_event(database_url, event_id) == before
    assert response.status_code == expected_status, response.text


def test_update_event_retains_own_code_id_and_seats(database_url, admin_client, existing_event, updated_details):
    event_id = existing_event["id"]
    original = stored_event(database_url, event_id)
    response = admin_client.put(f"/api/events/{event_id}", json=updated_details)
    assert response.status_code == 200, response.text
    assert stored_event(database_url, event_id) == {
        **original,
        "name": updated_details["name"],
        "venue": updated_details["venue"],
        "ticket_price": Decimal(updated_details["ticket_price"]),
    }


def test_update_event_conflicting_code_preserves_both_rows(
    database_url, admin_client, existing_event, event, updated_details
):
    other = admin_client.post("/api/events", json={**event, "event_code": f"{event['event_code']}-OTHER"})
    assert other.status_code == 201, other.text
    event_id = existing_event["id"]
    other_id = other.json()["id"]
    before = stored_event(database_url, event_id), stored_event(database_url, other_id)

    payload = {**updated_details, "event_code": other.json()["event_code"].lower()}
    response = admin_client.put(f"/api/events/{event_id}", json=payload)
    assert (stored_event(database_url, event_id), stored_event(database_url, other_id)) == before
    assert response.status_code == 409, response.text
    assert "code" in response.json()["detail"].lower()


@pytest.mark.parametrize(("authenticated", "expected_status"), [(True, 403), (False, 401)],
                         ids=["customer", "anonymous"])
def test_update_event_requires_admin(
    database_url, existing_event, updated_details, customer_client, authenticated, expected_status
):
    event_id = existing_event["id"]
    original = stored_event(database_url, event_id)
    headers = {"Authorization": customer_client.headers["Authorization"]} if authenticated else {}
    with TestClient(app) as client:
        response = client.put(f"/api/events/{event_id}", json=updated_details, headers=headers)
    assert stored_event(database_url, event_id) == original
    assert response.status_code == expected_status, response.text


def test_update_event_rejects_inventory_edits(database_url, admin_client, existing_event, updated_details):
    event_id = existing_event["id"]
    original = stored_event(database_url, event_id)
    response = admin_client.put(f"/api/events/{event_id}", json={**updated_details, "seats_available": 999})
    assert stored_event(database_url, event_id) == original
    assert response.status_code == 422, response.text


def test_update_event_unknown_id_returns_404(database_url, admin_client, updated_details):
    missing_id = uuid4()
    response = admin_client.put(f"/api/events/{missing_id}", json=updated_details)
    assert response.status_code == 404, response.text
    assert response.json() == {"detail": "Event not found."}
    assert stored_event(database_url, missing_id) is None


def test_customer_searches_upcoming_events_by_exact_case_insensitive_category(
    admin_client, customer_client, event
):
    code = event["event_code"]
    category = f"Theatre-{uuid4().hex}"
    matching = {**event, "category": category}
    longer_category = {**event, "event_code": f"{code}-LAB", "category": f"{category} Lab"}
    past = {
        **matching,
        "event_code": f"{code}-PAST",
        "starts_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
    }
    for payload in (matching, longer_category, past):
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get("/api/events/search", params={"category": category.upper()})

    assert response.status_code == 200, response.text
    assert [item["event_code"] for item in response.json()] == [code]


def test_customer_searches_upcoming_events_by_inclusive_utc_date_range(
    admin_client, customer_client, event
):
    start = datetime.fromisoformat(event["starts_at"]).replace(hour=0, minute=0, second=0)
    day_after_end = start + timedelta(days=3)
    tick = timedelta(microseconds=1)
    times = {
        "BEFORE": start - tick,
        "FIRST": start,
        "MIDDLE": start + timedelta(days=1, hours=12),
        "LAST": day_after_end - tick,
        "AFTER": day_after_end,
    }
    codes = {}
    for label, starts_at in times.items():
        codes[label] = f"{event['event_code']}-{label}"
        payload = {**event, "event_code": codes[label], "starts_at": starts_at.isoformat()}
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get(
        "/api/events/search",
        params={
            "date_from": start.date().isoformat(),
            "date_to": times["LAST"].date().isoformat(),
        },
    )

    assert response.status_code == 200, response.text
    returned = {item["event_code"] for item in response.json()}
    assert returned.intersection(codes.values()) == {codes["FIRST"], codes["MIDDLE"], codes["LAST"]}


def test_customer_searches_upcoming_events_by_inclusive_ticket_price_range(
    admin_client, customer_client, event
):
    future = event["starts_at"]
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    cases = [
        ("BELOW", "19.94", future),
        ("MIN", "19.95", future),
        ("MID", "24.50", future),
        ("MAX", "29.95", future),
        ("ABOVE", "29.96", future),
        ("PAST", "24.50", past),
    ]
    codes = {}
    for label, price, starts_at in cases:
        codes[label] = f"{event['event_code']}-{label}"
        payload = {**event, "event_code": codes[label], "ticket_price": price, "starts_at": starts_at}
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get(
        "/api/events/search", params={"min_price": "19.95", "max_price": "29.95"}
    )

    assert response.status_code == 200, response.text
    returned = {item["event_code"] for item in response.json()}
    assert returned.intersection(codes.values()) == {codes["MIN"], codes["MID"], codes["MAX"]}


def test_price_and_category_filters_must_both_match(admin_client, customer_client, event):
    code = event["event_code"]
    category = f"Concert-{code}"
    matching = {**event, "category": category, "ticket_price": "9.99"}
    expensive = {**matching, "event_code": f"{code}-HIGH", "ticket_price": "10.00"}
    other_category = {**event, "event_code": f"{code}-OTHER", "ticket_price": "9.99"}
    for payload in (matching, expensive, other_category):
        created = admin_client.post("/api/events", json=payload)
        assert created.status_code == 201, created.text

    response = customer_client.get(
        "/api/events/search", params={"category": category, "max_price": "9.99"}
    )
    assert response.status_code == 200, response.text
    assert [item["event_code"] for item in response.json()] == [code]
