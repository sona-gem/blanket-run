#!/usr/bin/env python3
"""Fire N parallel claims at the deployed API.
Seed first: stock = --stock at --point, and a shelter whose need is at least stock.
Example: python scripts/concurrency_test.py --url https://xxxx.lambda-url.REGION.on.aws \
         --point P1 --item blankets --shelter S1 --qty 3 --n 8 --stock 10
Keep --n within your Lambda concurrency quota. Then run the invariant checker."""
import argparse, json, sys, urllib.error, urllib.request, uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw.decode(errors="replace")}


def main():
    ap = argparse.ArgumentParser()
    for name, default in [("url", None), ("point", None), ("item", None), ("shelter", None)]:
        ap.add_argument(f"--{name}", required=True)
    ap.add_argument("--qty", type=int, default=3)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--stock", type=int, required=True)
    a = ap.parse_args()

    def one(i):
        body = {"claimId": str(uuid.uuid4()), "pointId": a.point, "item": a.item,
                "qty": a.qty, "shelterId": a.shelter, "volunteer": f"tester-{i}"}
        return post(a.url.rstrip("/") + "/claims", body)

    with ThreadPoolExecutor(max_workers=a.n) as pool:
        results = list(pool.map(one, range(a.n)))

    summary = Counter()
    for status, payload in results:
        if status == 201:
            summary["created"] += 1
        elif status == 409:
            summary[payload.get("error", "409")] += 1
        elif status == 429:
            summary["throttled_by_lambda"] += 1
        elif status == 503:
            summary["RETRY_LATER"] += 1
        else:
            summary[f"HTTP_{status}"] += 1
    print(dict(summary))

    max_wins = a.stock // a.qty
    clean = not (summary["throttled_by_lambda"] or summary["RETRY_LATER"])
    others = [k for k in summary if k.startswith("HTTP_")]
    ok = summary["created"] <= max_wins and not others
    if clean:
        ok = ok and summary["created"] == min(max_wins, a.n)
    print("PASS" if ok else "FAIL", f"(max possible wins: {max_wins})")
    print("Now run scripts/invariants.py")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()