# API Contract

Base URL is configured via `VITE_API_URL` (Lambda Function URL, payload format v2).

## Conventions

- All responses use JSON with one of two envelopes:
  - Success: `{ "ok": true, "data": <payload> }`
  - Error: `{ "ok": false, "error": "<ERROR_CODE>", "message": "<human-readable message>", ...extra }`
- All quantities (`qty`, `needed`, `fulfilled`, `remaining`, `delta`) are whole integers.
- Coordinates (`lat`, `lng`) are numbers in JSON (stored as `Decimal` in DynamoDB).

## Error Codes

| Code | HTTP Status | Meaning |
| --- | --- | --- |
| `INVALID_INPUT` | `400` | Missing, malformed, or out-of-range field |
| `CLAIM_NOT_FOUND` | `404` | No claim exists for the given `claimId` |
| `UNKNOWN_ITEM` | `404` | Unknown drop-off point, shelter, or item key |
| `STOCK_TOO_LOW` | `409` | Drop-off point has fewer items than requested (`nextOption` may be attached) |
| `EXCEEDS_NEED` | `409` | Claimed quantity exceeds shelter's remaining need (`nextOption` may be attached) |
| `CLAIM_NOT_ACTIVE` | `409` | Claim is already `delivered` or `cancelled` |
| `CLAIM_CHANGED` | `409` | Shelter request changed since claim was created; volunteer must confirm or adjust |
| `NOT_IMPLEMENTED` | `501` | Endpoint is still a stub |
| `RETRY_LATER` | `503` | DynamoDB transaction conflict after retries |

## Endpoints

### `GET /overview`

Returns current stock points, shelter requests, active/recent claims, and activity feed.

- **Response `200`:**
  ```json
  {
    "ok": true,
    "data": {
      "stock": [],
      "requests": [],
      "claims": [],
      "activity": []
    }
  }
  ```

### `POST /claims`

Atomically claims `qty` of `item` from `pointId` for `shelterId`.

- **Body:**
  ```json
  {
    "claimId": "uuid-v4",
    "pointId": "pt-north",
    "item": "blankets",
    "qty": 10,
    "shelterId": "sh-downtown",
    "volunteer": "Alex"
  }
  ```
- **Response `201`:** New claim created (`{ "ok": true, "data": { "claim": { ... } } }`).
- **Response `200`:** Existing claim returned for a repeated `claimId` (idempotent retry).
- **Response `409`:** `STOCK_TOO_LOW` or `EXCEEDS_NEED` with `{ "nextOption": { "pointId": "...", "shelterId": "...", "item": "...", "qty": 5 } }` or `{ "nextOption": null }`.
- **Response `503`:** `RETRY_LATER`.

### `POST /claims/{id}/adjust`

Adjusts a claim after a shelter updates its request (`qty` change) or acknowledges the change (`keep: true`).

- **Body:** `{ "qty": 8 }` **or** `{ "keep": true }`
- **Response `200`:** `{ "ok": true, "data": { "claim": { ... } } }`

### `POST /claims/{id}/deliver`

Marks an active claim as `delivered` and updates `Requests.fulfilled`.

- **Body:** `{}` (optional / empty)
- **Response `200`:** `{ "ok": true, "data": { "claim": { ... } } }`

### `POST /claims/{id}/cancel`

Cancels an active claim and returns reserved `qty` back to `Stock` and `Requests.remaining`.

- **Body:** `{}` (optional / empty)
- **Response `200`:** `{ "ok": true, "data": { "claim": { ... } } }`

### `PUT /requests/{shelterId}/{item}`

Sets a shelter's `needed` quantity for an item, incrementing `version` and updating `lastChange`.

- **Body:** `{ "needed": 25 }`
- **Response `200`:** `{ "ok": true, "data": { "request": { ... } } }`

### `POST /stock/{pointId}/{item}/delta`

Applies a non-zero integer `delta` (positive for donations, negative for corrections) to a drop-off point's stock.

- **Body:** `{ "delta": 15 }`
- **Response `200`:** `{ "ok": true, "data": { "stock": { ... } } }`

### `GET /runs?volunteer=name`

Returns claims for the named volunteer. Each run includes `changed: boolean` (true when `claim.requestVersion < request.version`) and `lastChange` from the shelter request.

- **Response `200`:**
  ```json
  {
    "ok": true,
    "data": {
      "runs": [
        {
          "claim": { "...": "..." },
          "changed": false,
          "lastChange": null
        }
      ]
    }
  }
  ```
