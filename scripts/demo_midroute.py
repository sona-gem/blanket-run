"""Drive the mid-route request-change demo against a configured API."""

import json
import os
import sys
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _request(
    api_url: str,
    path: str,
    body: dict[str, Any] | None = None,
    *,
    method: str | None = None,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = Request(
        f"{api_url.rstrip('/')}{path}",
        data=data,
        headers=headers,
        method=method or ("POST" if body is not None else "GET"),
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = {}
        message = (
            payload.get("message", str(exc)) if isinstance(payload, dict) else str(exc)
        )
        if path == "/claims" and (
            exc.code in {404, 501}
            or (
                isinstance(payload, dict)
                and payload.get("error") in {"NOT_IMPLEMENTED", "NOT_FOUND"}
            )
        ):
            raise RuntimeError(
                f"The POST /claims endpoint is not available (HTTP {exc.code}). "
                "Stop here; the claim-create handler must be deployed before this demo."
            ) from exc
        raise RuntimeError(f"{path} failed with HTTP {exc.code}: {message}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not call {path}: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("ok") is not True:
        code = (
            payload.get("error", "INVALID_RESPONSE")
            if isinstance(payload, dict)
            else "INVALID_RESPONSE"
        )
        message = (
            payload.get("message", "The API returned an invalid success envelope.")
            if isinstance(payload, dict)
            else "The API returned a non-object response."
        )
        if path == "/claims" and code in {"NOT_IMPLEMENTED", "NOT_FOUND"}:
            raise RuntimeError(
                f"The POST /claims endpoint is not available ({code}). "
                "Stop here; the claim-create handler must be deployed before this demo."
            )
        raise RuntimeError(f"{path} failed ({code}): {message}")
    data_payload = payload.get("data")
    if not isinstance(data_payload, dict):
        raise TypeError(f"{path} returned an invalid data object.")
    return data_payload


def _verify_clean_seed(data: dict[str, Any]) -> None:
    stock = {
        (row["pointId"], row["item"]): int(row["qty"]) for row in data.get("stock", [])
    }
    requests = {
        (row["shelterId"], row["item"]): row for row in data.get("requests", [])
    }
    expected_stock = {
        ("P1", "blankets"): 10,
        ("P1", "jackets"): 6,
        ("P2", "blankets"): 24,
        ("P2", "jackets"): 12,
        ("P3", "blankets"): 8,
        ("P3", "jackets"): 15,
    }
    expected_requests = {
        ("S1", "blankets"): 30,
        ("S1", "jackets"): 10,
        ("S2", "blankets"): 20,
        ("S2", "jackets"): 15,
        ("S3", "blankets"): 12,
        ("S3", "jackets"): 8,
    }
    clean_requests = {
        key: (
            int(row["needed"]),
            int(row["fulfilled"]),
            int(row["remaining"]),
            int(row["version"]),
        )
        for key, row in requests.items()
    }
    if stock != expected_stock or clean_requests != {
        key: (needed, 0, needed, 1) for key, needed in expected_requests.items()
    }:
        raise RuntimeError(
            "Demo data does not match the clean seed (stock or shelter requests differ). "
            "Run `python scripts/seed.py --reset --yes` first."
        )
    if data.get("claims"):
        raise RuntimeError(
            "Demo state is not clean: existing claims were found. "
            "Run `python scripts/seed.py --reset --yes` first."
        )


def main() -> int:
    api_url = os.environ.get("API_URL", "").strip()
    if not api_url:
        print("Set API_URL to the deployed Blanket Run API URL.", file=sys.stderr)
        return 2
    volunteer = os.environ.get("DEMO_VOLUNTEER", "Demo Volunteer").strip()
    if not volunteer:
        print("DEMO_VOLUNTEER must not be empty.", file=sys.stderr)
        return 2

    try:
        initial = _request(api_url, "/overview")
        _verify_clean_seed(initial)
        print(
            "Clean reset verified: P1 blankets 10, P2 blankets 24, S1 need 30, no claims."
        )

        claim = _request(
            api_url,
            "/claims",
            {
                "claimId": str(uuid.uuid4()),
                "pointId": "P1",
                "item": "blankets",
                "qty": 10,
                "shelterId": "S1",
                "volunteer": volunteer,
            },
        )
        claim_data = claim.get("claim")
        if not isinstance(claim_data, dict):
            raise TypeError("POST /claims succeeded without returning a claim.")
        claim_id = claim_data.get("claimId")
        if not claim_id:
            raise RuntimeError("POST /claims returned a claim without claimId.")
        print(f"Claim created: {claim_id}, 10 blankets from P1 for S1 ({volunteer}).")
        input("Press Enter after the volunteer is visibly en route to S1...")

        updated = _request(
            api_url,
            "/requests/S1/blankets",
            {"needed": 50},
            method="PUT",
        )
        request = updated.get("request", {})
        print(
            "S1 request updated: "
            f"needed={request.get('needed')}, remaining={request.get('remaining')}, "
            f"version={request.get('version')}, lastChange={request.get('lastChange')}"
        )

        query = urlencode({"volunteer": volunteer})
        runs_data = _request(api_url, f"/runs?{query}")
        print("Volunteer runs:")
        print(json.dumps(runs_data, indent=2, sort_keys=True))
        if not any(
            run.get("claim", {}).get("claimId") == claim_id
            and run.get("changed") is True
            for run in runs_data.get("runs", [])
        ):
            print(
                "WARNING: the new claim was not returned with changed=true. "
                "Check the runs endpoint, volunteer name, and deployed API version.",
                file=sys.stderr,
            )
        return 0
    except (RuntimeError, TypeError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            print("Demo interrupted.", file=sys.stderr)
            return 130
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
