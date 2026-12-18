#!/usr/bin/env python3
"""Verify the Guess Game flow through the published frontend endpoint."""

import argparse
import json
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8080")
    base_url = parser.parse_args().url.rstrip("/")

    with urlopen(f"{base_url}/", timeout=10) as response:
        home = response.read()
        assert response.status == 200 and b'<div id="root">' in home, (
            "The React home page was not served."
        )

    for route in ("/maker", "/breaker"):
        with urlopen(f"{base_url}{route}", timeout=10) as response:
            assert response.status == 200
            assert response.read() == home, f"Invalid React fallback at {route}."

    with urlopen(f"{base_url}/api/health", timeout=10) as response:
        assert json.load(response) == {"status": "ok"}, (
            "The Flask health endpoint did not answer through NGINX."
        )

    def post(path, payload):
        request = Request(
            f"{base_url}/api{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    game_id = post("/create", {"password": "kubernetes"}).get("game_id")
    assert isinstance(game_id, str) and game_id, "The game returned no valid ID."

    incorrect = post(f"/guess/{game_id}", {"guess": "docker"}).get("result")
    assert isinstance(incorrect, str) and incorrect.startswith("Incorrect"), (
        f"Unexpected incorrect-guess result: {incorrect!r}"
    )

    correct = post(f"/guess/{game_id}", {"guess": "kubernetes"}).get("result")
    assert correct == "Correct", f"Unexpected correct-guess result: {correct!r}"

    print(f"Guess Game smoke test passed through the frontend (game_id={game_id}).")


if __name__ == "__main__":
    main()
