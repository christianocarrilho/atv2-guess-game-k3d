#!/usr/bin/env python3
"""Generate bounded HTTP load through the Guess Game frontend."""

import argparse
import concurrent.futures
import http.client
import threading
import time
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8080")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--duration", type=int, default=90)
    parser.add_argument("--timeout", type=float, default=5)
    # The game's Flask development server closes every connection. Each
    # request therefore leaves one socket in TIME_WAIT for about 60 seconds in
    # the NGINX pod, and an unbounded rate exhausts its local ports. The
    # default rate scales the HPA without reaching that limit.
    parser.add_argument(
        "--rate", type=float, default=400, help="total requests per second"
    )
    args = parser.parse_args()

    if (
        args.concurrency < 1
        or args.duration < 1
        or args.timeout <= 0
        or args.rate <= 0
    ):
        parser.error("concurrency, duration, timeout and rate must be positive")

    parsed = urlsplit(args.url)
    if parsed.scheme != "http" or not parsed.hostname:
        parser.error("url must be an http URL with a hostname")

    port = parsed.port or 80
    base_path = parsed.path.rstrip("/")
    endpoint = f"{base_path}/api/health"
    deadline = time.monotonic() + args.duration
    lock = threading.Lock()
    totals = {"success": 0, "error": 0}

    interval = args.concurrency / args.rate

    def worker(index):
        success = 0
        error = 0
        connection = None
        next_send = time.monotonic() + index * interval / args.concurrency
        try:
            while True:
                now = time.monotonic()
                if now < next_send:
                    time.sleep(next_send - now)
                    now = time.monotonic()
                if now >= deadline:
                    break
                # Keep the pace without sending a burst after a slow response.
                next_send = max(next_send + interval, now)
                if connection is None:
                    connection = http.client.HTTPConnection(
                        parsed.hostname, port, timeout=args.timeout
                    )
                try:
                    connection.request("GET", endpoint)
                    response = connection.getresponse()
                    response.read()
                    if response.status == 200:
                        success += 1
                    else:
                        error += 1
                except Exception:
                    error += 1
                    connection.close()
                    connection = None
        finally:
            if connection is not None:
                connection.close()
            with lock:
                totals["success"] += success
                totals["error"] += error

    print(
        f"Starting load: url={endpoint} duration={args.duration}s "
        f"concurrency={args.concurrency} target_rate={args.rate:g} req/s",
        flush=True,
    )
    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=args.concurrency
    ) as executor:
        futures = [
            executor.submit(worker, index) for index in range(args.concurrency)
        ]
        for future in concurrent.futures.as_completed(futures):
            future.result()

    elapsed = time.monotonic() - started
    requests = totals["success"] + totals["error"]
    rate = requests / elapsed if elapsed else 0
    print(
        f"Load complete: duration={elapsed:.1f}s concurrency={args.concurrency} "
        f"success={totals['success']} errors={totals['error']} "
        f"rate={rate:.1f} req/s"
    )
    return 0 if totals["success"] > 0 and not totals["error"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
