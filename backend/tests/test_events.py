from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from backend.main import app


def test_authenticated_admin_can_create_event(database_url):
    credentials = {
        "email": f"organizer-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    starts_at = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=30)
    event = {
        "event_code": f"CONF-{uuid4().hex[:12].upper()}",
        "name": "Software Craft Conference",
        "venue": "City Hall",
        "category": "conference",
        "starts_at": starts_at.isoformat(),
        "ticket_price": "49.95",
        "seats_available": 80,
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
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        response = client.post("/api/events", json=event, headers=headers)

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
