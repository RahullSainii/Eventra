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
def customer_client():
    credentials = {
        "email": f"customer-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        login = client.post("/api/auth/login", json=credentials)
        assert login.status_code == 200

        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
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
