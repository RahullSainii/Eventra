"""Run Playwright against a new loopback-only PostgreSQL container."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

import psycopg
from argon2 import PasswordHasher


def run(*command, timeout=60):
    subprocess.run(command, check=True, timeout=timeout)


def seed():
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as conn:
        conn.execute(
            """INSERT INTO users (id,email,password_hash,role)
               VALUES (gen_random_uuid(),'admin@example.test',%s,'admin')""",
            (PasswordHasher().hash(os.environ["E2E_PASSWORD"]),),
        )
        for code, name, seats in [
            ("BAY", "Bay Nights", 8), ("JAZZ", "Jazz Garden", 5),
            ("LAST", "Last Light", 1), ("ART", "Studio Art", 4),
        ]:
            conn.execute(
                """INSERT INTO events
                (id,event_code,name,venue,category,starts_at,ticket_price,seats_available)
                VALUES (gen_random_uuid(),%s,%s,'River Hall','Music',
                        now()+interval '30 days',123.45,%s)""",
                (code, name, seats),
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "chrome", "firefox"], default="chromium")
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    name = "eventra-e2e-" + secrets.token_hex(6)
    password = secrets.token_urlsafe(32)
    os.environ.update(
        POSTGRES_PASSWORD=password, JWT_SECRET=secrets.token_urlsafe(40),
        E2E_PASSWORD=secrets.token_urlsafe(32), E2E_BROWSER=args.browser,
        PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
    )
    try:
        run("docker", "run", "--rm", "-d", "--name", name, "--tmpfs",
            "/var/lib/postgresql/data", "-p", "127.0.0.1::5432", "-e",
            "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=eventra_e2e", "postgres:17-alpine",
            timeout=180)
        address = subprocess.check_output(
            ["docker", "port", name, "5432/tcp"], text=True, timeout=10
        ).strip()
        os.environ["DATABASE_URL"] = f"postgresql://postgres:{password}@{address}/eventra_e2e"
        deadline = time.monotonic() + 60
        while True:
            try:
                with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3):
                    break
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)
        run(sys.executable, "-m", "alembic", "upgrade", "head")
        seed()
        os.chdir("frontend")
        run("node", "node_modules/playwright/cli.js", "test", timeout=360)
    finally:
        run("docker", "rm", "-f", name, timeout=30)


if __name__ == "__main__":
    main()
