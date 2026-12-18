"""Kubernetes readiness and liveness checks for the Guess Game backend."""

import argparse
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


def check(mode):
    """Run the selected Kubernetes probe mode and return an exit code."""
    try:
        if not flask_is_healthy():
            return 1
        flask_started = process_start_epoch()
    except (OSError, StopIteration, ValueError):
        return 1

    try:
        postgres_started = postgres_start_epoch()
    except (psycopg2.Error, KeyError, OSError, ValueError):
        # A database outage removes the pod from Service endpoints through
        # readiness. It must not restart every backend replica at once.
        return 0 if mode == "liveness" else 1

    # The game keeps one connection for the process lifetime. If PostgreSQL
    # restarted later, only a container restart can establish a new one.
    return 1 if postgres_started > flask_started else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("readiness", "liveness"))
    args = parser.parse_args()
    return check(args.mode)


if __name__ == "__main__":
    sys.exit(main())
