# Architecture

![Blanket Run AWS architecture slide](architecture-slide.png)

## System Overview

```mermaid
flowchart LR
  Amplify["AWS Amplify Hosting"] -->|Static assets| Browser["Browser (React + Vite + Leaflet)"]
  Browser -->|HTTPS Function URL v2| Lambda["AWS Lambda (Python 3.12)"]
  Lambda -->|TransactWriteItems / Get / Put / Scan| DynamoDB["Amazon DynamoDB (On-Demand)"]
  Lambda -.->|Optional Alert| SNS["Amazon SNS"]
```

- **Frontend:** Single-page React + TypeScript + Vite app hosted on AWS Amplify. Uses simple role-based tabs (`Overview`, `Volunteer`, `Shelter`, `Coordinator`, `Map`) and plain `fetch`.
- **Backend:** One Python 3.12 AWS Lambda behind a Function URL using payload format v2 (`rawPath` and `requestContext.http.method`).
- **Notifications (optional):** Amazon SNS topic (`SNS_TOPIC_ARN`) for shelter/coordinator alerts.

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `TABLE_PREFIX` | Optional prefix for default table names (default `""`) |
| `STOCK_TABLE` | Overrides `Stock` table name |
| `REQUESTS_TABLE` | Overrides `Requests` table name |
| `CLAIMS_TABLE` | Overrides `Claims` table name |
| `ACTIVITY_TABLE` | Overrides `Activity` table name |
| `SNS_TOPIC_ARN` | Optional SNS topic ARN |

## DynamoDB Data Model (4 On-Demand Tables)

> [!IMPORTANT]
> `status` and `item` are DynamoDB reserved words and **must always be aliased** via `ExpressionAttributeNames` (e.g. `#status`, `#item`) using the helper in `ddb.py`.
> `lat` and `lng` must be stored as `Decimal` in DynamoDB and serialized safely in JSON responses (`responses.py`).

### 1. `Stock`

- **Keys:** `pointId` (PK, String), `item` (SK, String)
- **Attributes:** `qty` (Number), `netDelta` (Number, total coordinator changes since seed), `pointName` (String), `lat` (Decimal), `lng` (Decimal)

### 2. `Requests`

- **Keys:** `shelterId` (PK, String), `item` (SK, String)
- **Attributes:** `needed` (Number), `fulfilled` (Number), `remaining` (Number), `version` (Number), `shelterName` (String), `lat` (Decimal), `lng` (Decimal), `lastChange` (map with `from`, `to`, and `at`, or null)

### 3. `Claims`

- **Keys:** `claimId` (PK, String)
- **Attributes:** `pointId` (String), `item` (String), `originalQty` (Number), `qty` (Number), `shelterId` (String), `volunteer` (String), `requestVersion` (Number), `status` (String: `claimed` | `delivered` | `cancelled`), `createdAt` (String ISO-8601)

### 4. `Activity`

- **Keys:** `feed` (PK, String), `sk` (SK, String)
- **Attributes:** `kind` (String), `text` (String)

> [!NOTE]
> `GET /runs?volunteer=name` scans the `Claims` table for matching volunteer runs. This is intentional for hackathon demo scale; a production deployment would add a GSI on `volunteer`.

## Data Invariants

These invariants must hold after every successful request and are checked by `scripts/invariants.py`:

1. **Non-negative stock:** `Stock.qty >= 0` for every `(pointId, item)`.
2. **Stock conservation:** For each `(pointId, item)`, `current Stock.qty + sum(qty of claimed or delivered Claims) == seeded qty + sum(net deltas)`.
3. **Request balance:** For each `(shelterId, item)`, `Requests.remaining == Requests.needed - Requests.fulfilled - sum(qty of claimed Claims)`.

4. **Delivery totals:** `Requests.fulfilled == sum(qty of delivered Claims)`.
