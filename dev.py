"""Local development only. Never use the test or deployment database URL."""
import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_urlsafe
from uuid import UUID

import psycopg


def configure():
    path = Path(".env")
    if not path.exists():
        with path.open("x", encoding="utf8") as config:
            for key in ("EVENTRA_DB_PASSWORD", "JWT_SECRET"):
                print(f"{key}={token_urlsafe(40)}", file=config)
    settings = {}
    for line in path.read_text(encoding="utf8").splitlines():
        key, _, value = line.partition("=")
        if key in ("EVENTRA_DB_PASSWORD", "JWT_SECRET"):
            settings[key] = value.strip()
    if any(len(settings.get(key, "")) < 32 for key in ("EVENTRA_DB_PASSWORD", "JWT_SECRET")):
        raise SystemExit("Set both local secrets in .env using at least 32 random URL-safe characters.")
    os.environ.update(settings)
    password = settings["EVENTRA_DB_PASSWORD"]
    os.environ["DATABASE_URL"] = f"postgresql://eventra:{password}@127.0.0.1:5433/eventra_dev"


def seed(connection):
    events = [
        ("DEMO-MUSIC", "Demo · Evening Sessions", "Indigo Hall", "Concert", 799, 45),
        ("DEMO-TECH", "Demo · Design Week", "Studio One", "Conference", 1200, 0),
        ("DEMO-ART", "Demo · Print Workshop", "Art House", "Workshop", 350, 12),
    ]
    series = [
        ("SKY", "Skyline Sound Festival", "Riverfront Arena, Mumbai", "Music", "1499.50", 84),
        ("FORM", "Form & Future Summit", "Meridian Centre, Bengaluru", "Conference", "2499", 7),
        ("PAINT", "Watercolour Sundays", "Pine Studio, Pune", "Art", "650", 22),
        ("HOOPS", "City Basketball Finals", "East Court, Delhi", "Sports", "499", 0),
        ("TABLE", "The Coastal Table", "Palm House, Kochi", "Food", "1899", 4),
        ("STAGE", "Letters from the Monsoon", "Lotus Theatre, Chennai", "Theatre", "850", 62),
        ("RUN", "Lakeside Sunrise 5K", "Lake Park, Hyderabad", "Running", "0", 128),
        ("MIC", "Off Script Comedy Club", "The Attic, Mumbai", "Comedy", "399", 8),
        ("BLUE", "Blue Hour Quartet", "The Loft, Kolkata", "Jazz", "999.95", 34),
        ("MOVE", "Rhythm in Motion", "Cedar Stage, Delhi", "Dance", "750", 0),
        ("FRAME", "Midnight Shorts Festival", "West End Cinema, Pune", "Film", "299", 70),
        ("LENS", "Old Town Photo Walk", "Market Square, Jaipur", "Photography", "450", 6),
    ]
    now = datetime.now(timezone.utc)
    for index, (code, name, venue, category, price, seats) in enumerate(series + events, 1):
        start = (now + timedelta(days=index * 2)).replace(
            hour=1 if category in ("Running", "Photography") else 13,
            minute=0, second=0, microsecond=0,
        )
        # Add a fresh occurrence only when the previous one has passed.
        if index <= len(series):
            prefix = f"DEMO-{code}-"
            upcoming = connection.execute(
                "SELECT 1 FROM events WHERE starts_with(event_code, %s) AND starts_at > now()",
                (prefix,),
            ).fetchone()
            if upcoming:
                continue
            code = prefix + start.strftime("%Y%m%d")
        connection.execute(
            """INSERT INTO events
               (id, event_code, name, venue, category, ticket_price, seats_available, starts_at)
               VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (event_code) DO NOTHING""",
            (code, name, venue, category, price, seats, start),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("setup", "serve", "seed"):
        commands.add_parser(name)
    commands.add_parser("promote").add_argument("account_id", type=UUID)
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    configure()
    if args.action == "setup":
        subprocess.run(["docker", "compose", "-f", "compose.dev.yaml", "up", "-d", "--wait"], check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    elif args.action == "serve":
        import uvicorn

        uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, access_log=False)
    else:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as connection:
            if args.action == "seed":
                seed(connection)
            else:
                updated = connection.execute(
                    "UPDATE users SET role = 'admin' WHERE id = %s", (args.account_id,)
                )
                if updated.rowcount != 1:
                    raise SystemExit("Unknown development account ID.")


if __name__ == "__main__":
    main()
