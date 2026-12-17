# Blanket Run

Turn donated blankets and jackets into verified shelter deliveries without double-claiming stock.

## The Problem & Who It Is For

During cold-weather drives, volunteer groups collect donated winter gear at drop-off points and coordinate deliveries to local shelters. Spreadsheets and group chats break down fast:

- **Volunteers** arrive at a drop-off point only to find another volunteer already claimed the last boxes.
- **Shelters** update their needs while a volunteer is already mid-route, leaving drivers with outdated quantities.
- **Coordinators** lack a live view of remaining stock, active runs, and unfulfilled shelter needs.

Blanket Run gives **Coordinators**, **Volunteers**, and **Shelters** a shared view backed by DynamoDB transactions so stock is never double-claimed and mid-route request changes are surfaced immediately.

## Status

Everything below reflects the current state of the repository. Only the project scaffold, shared backend helpers, and frontend API/session client are implemented so far.

| Area | Status | Notes |
| --- | --- | --- |
| Project scaffold, CI, docs & ownership | [x] Done | Repo layout, CI workflow, CODEOWNERS, API contract |
| Backend core helpers (`router`, `responses`, `validation`, `geo`, `ddb`) | [x] Done | Implemented with unit tests |
| Frontend API client & `sessionStorage` role session | [x] Done | Typed fetch wrapper + split endpoint modules |
| Transaction engine (`txn.py`) & `POST /claims` | [ ] TODO | Stubbed (`501 NOT_IMPLEMENTED`) |
| Claim lifecycle (`adjust`, `deliver`, `cancel`) | [ ] TODO | Stubbed (`501 NOT_IMPLEMENTED`) |
| Shelter requests (`PUT /requests/...`) & `GET /runs` | [ ] TODO | Stubbed (`501 NOT_IMPLEMENTED`) |
| Stock deltas (`POST /stock/.../delta`) & `GET /overview` | [ ] TODO | Stubbed (`501 NOT_IMPLEMENTED`) |
| Frontend pages (`Overview`, `Volunteer`, `Shelter`, `Coordinator`, `MapView`) | [ ] TODO | Placeholder components with TODOs |
| Scripts (`seed.py`, `invariants.py`, `concurrency_test.py`) | [ ] TODO | Stubbed CLI entrypoints |
| AWS infrastructure (`infra/`) | [ ] TODO | SAM template / console setup pending |

## How It Works (The Two Hard Parts)

1. **No double-claiming stock (`POST /claims`)**
   Claiming blankets uses a DynamoDB `TransactWriteItems` call with conditional writes: it atomically decrements the drop-off point's `Stock`, increments the shelter's `Requests` claim reservation (`remaining`), writes the `Claims` record (`attribute_not_exists(claimId)`), and appends an `Activity` item. A client-generated UUID (`claimId`) makes retries idempotent: repeating the same `claimId` returns `200` with the existing claim instead of decrementing stock twice.

2. **Mid-route shelter changes (`GET /runs` + `POST /claims/{id}/adjust`)**
   Each shelter request tracks a monotonically increasing `version` and `lastChange` summary. When a shelter updates `needed`, `version` increments. When the volunteer checks their runs (`GET /runs?volunteer=...`), any active claim whose `requestVersion` lags behind the current request `version` is flagged with `changed: true` and `lastChange`, prompting the volunteer to adjust or keep their run.

## Architecture

```mermaid
flowchart LR
  Browser["Browser (React + Vite + Leaflet)"] -->|Static Hosting| Amplify["AWS Amplify"]
  Browser -->|HTTPS JSON| FnUrl["Lambda Function URL (Payload v2)"]
  FnUrl --> Lambda["Python 3.12 Lambda (blanket_run)"]
  Lambda --> DDB[("Amazon DynamoDB (4 On-Demand Tables)")]
  Lambda -.->|Optional Notifications| SNS["Amazon SNS"]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full table schemas, reserved-word rules, and data invariants.

## Tech Stack

- **Backend:** Python 3.12, single AWS Lambda behind a Function URL (payload format v2), `boto3`, Amazon DynamoDB, optional Amazon SNS
- **Backend Tooling:** `pytest`, `ruff`, `moto[dynamodb]` (dev only)
- **Frontend:** React, TypeScript, Vite, `leaflet` + `react-leaflet`, plain `fetch`, `sessionStorage` (no state or router library)
- **Hosting & CI:** AWS Amplify (frontend), GitHub Actions (`ruff` + `pytest` for backend, `lint` + `build` for frontend)

## Repo Layout

```text
.
├── .github/
│   ├── CODEOWNERS
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── workflows/ci.yml
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── src/blanket_run/
│   │   ├── handler.py
│   │   ├── router.py
│   │   ├── responses.py
│   │   ├── errors.py
│   │   ├── validation.py
│   │   ├── ddb.py
│   │   ├── geo.py
│   │   ├── txn.py
│   │   └── handlers/
│   └── tests/
├── docs/
│   ├── API_CONTRACT.md
│   ├── ARCHITECTURE.md
│   ├── TESTING.md
│   └── WRITEUP.md
├── frontend/
│   ├── .env.example
│   ├── package.json
│   └── src/
│       ├── types.ts
│       ├── api/
│       ├── lib/session.ts
│       ├── pages/
│       └── App.tsx
├── infra/
│   └── README.md
├── scripts/
│   ├── seed.py
│   ├── invariants.py
│   └── concurrency_test.py
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

## Getting Started

### Backend

```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

## Configuration

### Backend Environment Variables

| Variable | Description | Default |
| --- | --- | --- |
| `TABLE_PREFIX` | Optional prefix prepended to default table names | `""` |
| `STOCK_TABLE` | DynamoDB table name for drop-off stock | `${TABLE_PREFIX}Stock` |
| `REQUESTS_TABLE` | DynamoDB table name for shelter requests | `${TABLE_PREFIX}Requests` |
| `CLAIMS_TABLE` | DynamoDB table name for volunteer claims | `${TABLE_PREFIX}Claims` |
| `ACTIVITY_TABLE` | DynamoDB table name for the activity feed | `${TABLE_PREFIX}Activity` |
| `SNS_TOPIC_ARN` | Optional SNS topic ARN for notifications | `""` |

### Frontend Environment Variables

| Variable | Description |
| --- | --- |
| `VITE_API_URL` | Base URL of the deployed Lambda Function URL (no trailing slash) |

## API Overview

All responses follow `{ "ok": true, "data": ... }` or `{ "ok": false, "error": "CODE", "message": "..." }`.

- `GET /overview`
- `POST /claims`
- `POST /claims/{id}/adjust`
- `POST /claims/{id}/deliver`
- `POST /claims/{id}/cancel`
- `PUT /requests/{shelterId}/{item}`
- `POST /stock/{pointId}/{item}/delta`
- `GET /runs?volunteer=name`

See [docs/API_CONTRACT.md](docs/API_CONTRACT.md) for request bodies, status codes, and error contracts.

## Testing

- Backend unit tests run locally with `pytest` (no AWS account required).
- Linting and formatting run with `ruff check` and `ruff format --check`.
- See [docs/TESTING.md](docs/TESTING.md) for the test plan, including upcoming concurrency and invariant verification.

## Demo Notes

- **No authentication:** The UI uses a name-only role picker (`Coordinator`, `Volunteer`, `Shelter`) stored in `sessionStorage` so two browser windows can act as two different volunteers. It is **not** access control.
- **Seed data only:** Hackathon demo runs against seeded drop-off points and shelters (`scripts/seed.py`).
- **DynamoDB Scan in `GET /runs`:** Acceptable at hackathon demo scale; a production version would add a GSI on `volunteer`.

## Deployment

- **Frontend:** AWS Amplify connected to `main` (build root `frontend/`).
- **Backend:** Single Python 3.12 AWS Lambda with a Function URL (payload format v2) and four on-demand DynamoDB tables.
- See [infra/README.md](infra/README.md) for infrastructure setup notes.

## Team

- **Person A (`@person-a`)** — Claims create/cancel, DynamoDB transactions (`txn.py`), Volunteer page, concurrency test
- **Person B (`@person-b`)** — Requests, runs, claims adjust/deliver, Shelter page
- **Person C (`@person-c`)** — Stock deltas, overview, Overview / Coordinator / MapView pages, seed script
- **Person D (`@person-d`)** — Infra, CI, invariants script, README, documentation

## AI Tools Used

- To be filled in by the team (see [docs/WRITEUP.md](docs/WRITEUP.md)).

## License

MIT — see [LICENSE](LICENSE).
