# Contract Additions

These shapes extend `docs/API_CONTRACT.md` without changing its existing routes or
success/error envelopes. Quantities are whole integers. Coordinates and distance
values are JSON numbers. `lastChange` is an object or `null`:

```json
{ "from": 30, "to": 50, "at": "2026-12-17T06:00:00Z" }
```

`at` is an ISO-8601 UTC timestamp.

## `PUT /requests/{shelterId}/{item}`

Request:

```json
{ "needed": 25 }
```

Success `200`:

```json
{
  "ok": true,
  "data": {
    "request": {
      "shelterId": "S1",
      "item": "blankets",
      "needed": 25,
      "fulfilled": 0,
      "remaining": 25,
      "version": 2,
      "shelterName": "St Mary's Night Shelter",
      "lat": 9.5985,
      "lng": 76.526,
      "lastChange": { "from": 30, "to": 25, "at": "2026-12-17T06:00:00Z" },
      "unmet": 25,
      "overAllocatedBy": 0
    }
  }
}
```

`remaining` may be negative; in that case `unmet` is zero and
`overAllocatedBy` is its absolute value. `needed` below `fulfilled` is invalid.
After three version-condition retries, `REQUEST_CONFLICT` is returned.

## `GET /runs?volunteer=name`

Each entry in `data.runs` is newest-first:

```json
{
  "claim": {
    "claimId": "uuid",
    "pointId": "P1",
    "item": "blankets",
    "shelterId": "S1",
    "originalQty": 10,
    "qty": 8,
    "requestVersion": 1,
    "status": "claimed"
  },
  "request": {
    "shelterName": "St Mary's Night Shelter",
    "needed": 30,
    "fulfilled": 0,
    "remaining": 22,
    "version": 2,
    "lastChange": { "from": 25, "to": 30, "at": "2026-12-17T06:00:00Z" }
  },
  "changed": true,
  "lastChange": { "from": 25, "to": 30, "at": "2026-12-17T06:00:00Z" },
  "unmet": 22,
  "overAllocatedBy": 0,
  "maxAdjustQty": 30
}
```

`maxAdjustQty = claim.qty + min(stock.qty, max(0, request.remaining))`.
The scan and both batch gets are consistent and paginated.

## `POST /claims/{id}/adjust`

Request is exactly one of:

```json
{ "keep": true }
```

```json
{ "qty": 8 }
```

Success `200`:

```json
{ "ok": true, "data": { "claim": { "...": "current claim fields" }, "maxAdjustQty": 30 } }
```

`keep` acknowledges the current request version without changing quantity.
Claim changes, including keep, guard on `status = claimed AND qty = :seen`.

## `POST /claims/{id}/deliver`

Request body may be empty or `{}`. Success `200`:

```json
{
  "ok": true,
  "data": {
    "claim": { "...": "current claim fields; status is delivered" },
    "request": {
      "shelterId": "S1",
      "item": "blankets",
      "shelterName": "St Mary's Night Shelter",
      "needed": 30,
      "fulfilled": 8,
      "remaining": 12,
      "unmet": 12,
      "overAllocatedBy": 0,
      "version": 2,
      "lastChange": null
    },
    "alreadyDone": true
  }
}
```

`alreadyDone` is present and `true` only for an idempotent repeat. Delivery
increments `fulfilled` once and does not change `remaining` or write Activity.

## `POST /stock/{pointId}/{item}/delta`

Request:

```json
{ "delta": -2 }
```

Success `200`: `{ "ok": true, "data": { "stock": { "...": "updated stock fields" } } }`.
`delta` must be a nonzero whole integer; the update cannot create a missing key
or make `qty` negative.

## `GET /overview?from={pointId}`

`from` is optional. Unknown `from` is `INVALID_INPUT`. Success includes both the
grouped fields below and the existing contract fields `stock`, `requests`,
`claims`, and `activity`. `activity` is an empty array while the feed is cut.

```json
{
  "ok": true,
  "data": {
    "points": [
      {
        "pointId": "P1",
        "name": "Kottayam Collection Point",
        "lat": 9.5916,
        "lng": 76.5222,
        "distanceKm": 0.0,
        "items": [{ "item": "blankets", "qty": 10 }]
      }
    ],
    "shelters": [
      {
        "shelterId": "S1",
        "name": "St Mary's Night Shelter",
        "lat": 9.5985,
        "lng": 76.526,
        "distanceKm": 0.8,
        "requests": [
          {
            "item": "blankets",
            "needed": 30,
            "fulfilled": 0,
            "remaining": 20,
            "claimedOpen": 10,
            "unmet": 20,
            "overAllocatedBy": 0,
            "version": 1,
            "lastChange": null
          }
        ]
      }
    ],
    "claims": [],
    "stock": [],
    "requests": [],
    "activity": []
  }
}
```

Without `from`, points and shelters are sorted by name and omit `distanceKm`.
With `from`, both are sorted nearest-first and include haversine distance rounded
to one decimal place. The existing `stock` and `requests` arrays retain their
row fields; request rows also include `claimedOpen`, `unmet`,
`overAllocatedBy`, and a nullable `lastChange`. `claims` contains the newest 20.

## Errors

Errors use `{ "ok": false, "error": code, "message": "..." }`; fields below are
additional to that envelope:

| Code | HTTP | Additional fields | Used for |
|---|---:|---|---|
| `INVALID_INPUT` | 400 | None | Invalid/missing fields; `needed < fulfilled`; unknown overview `from` |
| `UNKNOWN_ITEM` | 404 | None | Missing request or stock key |
| `CLAIM_NOT_FOUND` | 404 | None | Missing claim |
| `CLAIM_NOT_ACTIVE` | 409 | None | Adjust/deliver on cancelled or otherwise inactive claim |
| `CLAIM_CHANGED` | 409 | `claim`: current claim | Claim guard changed after retry |
| `REQUEST_CONFLICT` | 409 | None | Request version still conflicts after three retries |
| `STOCK_TOO_LOW` | 409 | `available`: current whole-unit stock | Stock delta or adjustment cannot be applied |
| `EXCEEDS_NEED` | 409 | `remaining`: current whole-unit need | Adjustment exceeds remaining need |
| `RETRY_LATER` | 503 | None | Transaction conflict/throttling retries exhausted |

`REQUEST_CONFLICT` is an approved addition for shelter request version retries;
`docs/API_CONTRACT.md` remains unchanged.
