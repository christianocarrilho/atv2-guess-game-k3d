"""Kubernetes liveness check for the Guess Game backend.

The game opens one PostgreSQL connection when the Flask process starts and
never reconnects. If PostgreSQL restarts later, that connection is broken while
/health keeps answering 200. This check fails only in that case, so the kubelet
restarts the backend container and the game opens a new connection.
"""

import os
import sys
from urllib.request import urlopen

import psycopg2


def process_start_epoch(pid=1):
    """Return the process start time as Unix epoch seconds."""
    with open("/proc/stat", encoding="utf-8") as stat_file:
        boot_time = next(
            int(line.split()[1])
            for line in stat_file
            if line.startswith("btime")
        )
    with open(f"/proc/{pid}/stat", encoding="utf-8") as process_file:
        fields = process_file.read().rsplit(")", 1)[1].split()
    return boot_time + int(fields[19]) / os.sysconf("SC_CLK_TCK")


def postgres_start_epoch():
    """Query PostgreSQL start time using a fresh authenticated connection."""
    connection = psycopg2.connect(
        dbname=os.environ["FLASK_DB_NAME"],
        user=os.environ["FLASK_DB_USER"],
        password=os.environ["FLASK_DB_PASSWORD"],
        host=os.environ["FLASK_DB_HOST"],
        port=int(os.environ.get("FLASK_DB_PORT", "5432")),
        connect_timeout=2,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT extract(epoch FROM pg_postmaster_start_time())")
            return float(cursor.fetchone()[0])
    finally:
        connection.close()


def flask_is_healthy():
    """Return whether the local Flask health endpoint answers successfully."""
    with urlopen("http://127.0.0.1:5000/health", timeout=2) as response:
        return response.status == 200


def check():
    """Return 1 only when the container needs a restart."""
    try:
        if not flask_is_healthy():
            return 1
        flask_started = process_start_epoch()
    except (OSError, StopIteration, ValueError):
        return 1

    try:
        postgres_started = postgres_start_epoch()
    except (psycopg2.Error, KeyError, OSError, ValueError):
        # During a database outage a restart cannot help, and failing here
        # would restart every backend replica at once.
        return 0

    # If PostgreSQL started after Flask, the game's only connection is broken.
    return 1 if postgres_started > flask_started else 0


if __name__ == "__main__":
    sys.exit(check())
