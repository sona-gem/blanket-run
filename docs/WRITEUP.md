# Blanket Run — Hackathon Write-up

Live Application: https://blanket-run-rqbe8f.amplify.app/  
Public Source Code: https://github.com/sona-gem/blanket-run

## 1. Problem Statement

During winter donation drives, volunteer groups collect blankets and jackets at multiple drop-off points and distribute them to nearby shelters. However, coordinating these activities through spreadsheets and group chats creates several challenges.

- Double-Claimed Stock: Multiple volunteers may attempt to collect the same remaining stock, resulting in wasted trips, fuel, and volunteer time.
- Changing Shelter Requirements: Shelters may update their required quantities while a volunteer is already on the way, leaving drivers with outdated pickup information.
- Lack of Shared Visibility: Coordinators often lack an updated view of available inventory, active pickups, and unmet shelter demand across different locations.

These coordination gaps can result in inefficient distribution and make it harder to ensure that available winter supplies reach shelters that need them.

## 2. What We Built

Blanket Run is a web-based winter donation coordination platform that connects donation coordinators, volunteers, and shelters through a shared workspace.

It provides three role-based demo interfaces:

- Coordinator: Monitors collection-point inventory, shelter demand, active claims, and distribution activity through a central dashboard and interactive map.
- Volunteer: Views collection points, explores nearby shelters, claims available supplies, and manages ongoing delivery runs.
- Shelter: Submits and updates requested quantities of blankets and jackets as requirements change.

### Core Features

1. Atomic Pickup Claims

Volunteers can select collection points and claim available quantities for shelter deliveries. The backend uses transactional database operations and conditional writes to prevent multiple volunteers from successfully claiming unavailable stock.

If a claim fails because stock is insufficient or a shelter's requirement has already been met, the system returns a clear error and suggests a nearby viable alternative through `nextOption`, when available.

2. Mid-Route Request Change Detection

Shelters can modify their requested quantities even while a volunteer has an active run.

Every request update increments a version counter. The volunteer's "My Runs" page polls the backend every five seconds and detects when the request version has changed.

A notification banner informs the volunteer about the update and allows them to explicitly adjust their current load or keep the existing claim. They can also cancel the run to release reserved stock or mark the delivery as completed.

3. Coordinator Dashboard and Interactive Map

The coordinator dashboard provides an overview of:

- Available stock across collection points.
- Unmet shelter requirements.
- Active pickup claims and delivery runs.
- Distribution activity and inventory changes.
- An interactive Leaflet map displaying collection points and shelters.

4. Location-Based Alternatives

The application uses the Haversine formula to calculate straight-line distances and sort nearby shelters. When a claim cannot be fulfilled, the backend can suggest an alternative collection point or shelter with available capacity.

### User Workflow

1. Shelter Requests: A shelter submits its required quantities of blankets and jackets.
2. Coordinator Monitors: The coordinator views available stock and outstanding shelter requirements.
3. Volunteer Claims: A volunteer selects a collection point and reserves an available quantity for a shelter.
4. Request Changes: If the shelter updates its requirements, the active volunteer is notified through version-change detection.
5. Delivery Completion: The volunteer adjusts, keeps, cancels, or marks the run as delivered. The corresponding records are updated.

The demonstration uses synthetic collection-point and shelter data from the Kottayam area.

## 3. What Makes Blanket Run Unique

Unlike a basic inventory management application, Blanket Run focuses on handling coordination failures that occur during real-world donation distribution.

- Transactional Double-Claim Prevention: Atomic DynamoDB transactions and conditional writes prevent simultaneous volunteers from successfully reserving the same limited stock.
- Mid-Route Change Handling: Version counters identify changes to shelter requirements without silently overwriting an active volunteer's claim.
- Smart Alternatives: Failed claims can return alternative quantities, collection points, or shelters with available capacity.
- Unified Coordination: Inventory, shelter demand, volunteer runs, and distribution activity are brought together in one workspace.

## 4. AWS Architecture and Implementation

Blanket Run uses a serverless AWS architecture to separate frontend hosting, backend processing, data storage, and notifications.

### AWS Amplify - Frontend Hosting

AWS Amplify Hosting builds and serves the React, TypeScript, and Vite frontend from the GitHub repository. The application uses React Leaflet for interactive maps, with the backend endpoint configured through `VITE_API_URL` at build time.

### AWS Lambda - Backend and API Logic

A Python 3.12 Lambda function runs behind an AWS Lambda Function URL using payload format v2. It handles the application's eight REST endpoints:

- `/overview`
- `/claims`
- `/adjust`
- `/deliver`
- `/cancel`
- `/requests`
- `/stock/delta`
- `/runs`

A shared API router centralizes the business logic and handles operations involving inventory, claims, shelter requests, and delivery runs.

### Amazon DynamoDB - Database and Transactional Correctness

Four on-demand DynamoDB tables store the application's data:

- `Stock` — Collection-point inventory.
- `Requests` — Shelter requirements and request versions.
- `Claims` — Volunteer pickup claims and active runs.
- `Activity` — Recorded application activities.

DynamoDB transactional writes (`TransactWriteItems`), conditional updates, consistent reads, idempotency keys, and request version counters help maintain data consistency.

For example, if two volunteers simultaneously attempt to claim the last ten blankets, the transactional operation allows only one valid claim to succeed. The other receives a `409 STOCK_TOO_LOW` response instead of reserving unavailable inventory.

Idempotency keys also help prevent duplicate stock deductions when a client retries the same claim request.

### Amazon SNS - Notifications

Amazon SNS supports best-effort email notifications following successful pickup claims and shelter request updates, when the SNS topic and email subscribers are configured.

SNS publishing happens after the database transaction, so a notification failure does not undo a successful inventory operation.

### Architecture Reference

For additional implementation details, refer to:

- `ARCHITECTURE.md` - Application architecture and service interactions.
- `../infra/README.md` - AWS infrastructure and setup instructions.

## 5. Testing and Validation

Blanket Run uses automated, integration, concurrency, browser, and usability testing to validate its inventory management, request coordination, and delivery workflows.

### Automated Backend and Frontend Testing

The development workflow includes automated checks executed locally and through GitHub Actions.

- Backend Testing: pytest is used to test API routing, input validation, claim transactions, retries, alternative pickup selection, stock adjustments, shelter request updates, delivery lifecycle operations, SNS notifications, and seed and invariant checks.
- Code Quality: Ruff performs Python linting and formatting checks.
- Frontend Testing: ESLint checks frontend code quality, while the production build verifies that the React and TypeScript application compiles successfully.
- Continuous Integration: GitHub Actions automates backend checks and frontend build validation.

### DynamoDB Integration Testing

The application includes 17 integration scenarios executed against DynamoDB Local using a disposable in-memory database.

These scenarios validate database operations and application behaviour, including inventory updates, pickup claims, request modifications, and transactional consistency.

### Concurrency and Data Consistency Testing

The project includes dedicated scripts for testing simultaneous claims and checking inventory invariants.

- Simultaneous Claims: Two volunteers attempt to claim the last available stock. Only one claim should succeed, while the other receives a `409 STOCK_TOO_LOW` response.
- Parallel Request Testing: Eight concurrent requests attempt to claim three blankets each against an available stock of ten. When all requests are processed successfully, three claims should succeed, leaving one blanket in stock.
- Idempotency: Retrying an existing claim ID should not result in duplicate stock deductions.
- Invariant Checking: `scripts/invariants.py` validates inventory and claim consistency against the canonical seeded quantities and recorded stock adjustments.

The concurrency test also distinguishes Lambda throttling and retryable conflicts from successful claim processing.

### Browser Workflow Testing

Manual browser testing covers the application's main user journeys:

| Test Scenario | What It Validates |
|---|---|
| First Visit | Role selection, independent volunteer sessions, and initial Kottayam inventory and shelter demand. |
| Interactive Map | Collection-point markers, shelter selection, and straight-line distance sorting. |
| Stock and Shelter Updates | Stock adjustments, insufficient-stock rejection, and updated shelter requirements. |
| Double-Claim Prevention | Simultaneous volunteer claims and alternative suggestions after a failed claim. |
| Mid-Route Changes | Request-version detection and the volunteer's Keep and Adjust options. |
| Delivery and Cancellation | Delivery completion, stock restoration, and updates to remaining shelter requirements. |

### Usability Testing

A usability test script is designed for participants outside the development team to evaluate three key tasks:

1. Finding the available blanket stock at the Kottayam collection point.
2. Updating a shelter's requested blanket quantity.
3. Identifying and understanding changes to a shelter request and an active volunteer run.

Observations include task completion, time taken, navigation difficulties, error-message clarity, and accessibility issues involving keyboard navigation, focus, contrast, zoom, and mobile screen widths.

## Hosted Environment Validation

The deployed application can also be validated using the concurrency and invariant-checking scripts against the hosted API.

Hosted tests require a clean, team-approved seed state and coordination to pause other inventory updates during validation. Demo data is reset before recording the final demonstration.
## 6. Expected Impact

Blanket Run aims to make winter donation distribution more coordinated and efficient.

- Fewer Wasted Trips: Preventing duplicate claims helps reduce unnecessary volunteer pickups and transportation costs.
- Better Resource Allocation: Coordinators can identify available supplies and unmet shelter demand more easily.
- Improved Coordination: Volunteers can respond to changing shelter requirements instead of relying on outdated pickup information.
- Greater Accountability: Recorded claims, cancellations, deliveries, and stock changes provide a clearer view of distribution activity.

The same coordination model could potentially be extended to food drives, medical supply distribution, and disaster-relief logistics.

## 7. Limitations and Future Scope

The current application is a hackathon demonstration and has certain limitations:

- The role picker is a demo convenience stored in `sessionStorage`, not an authentication or access-control system.
- Shelter identity verification is not implemented.
- The `/runs` endpoint uses a DynamoDB Scan, which is suitable for the current demonstration scale but would need optimization for larger datasets.
- Request-change detection relies on five-second polling rather than push-based real-time communication.
- Delivery completion is recorded by the volunteer without recipient OTP or photographic confirmation.
- Initial collection-point and shelter records are populated using synthetic seed data.

## Future Improvements

Potential extensions include:

- Amazon Cognito authentication and role-based access control.
- A DynamoDB Global Secondary Index to optimize volunteer-run queries.
- Push-based notifications for faster request updates.
- OTP-based or recipient-confirmed delivery verification.
- GPS-based volunteer tracking.
- Analytics and demand forecasting to support better donation distribution.

## 8. Technologies and Tools Used

| Category | Technologies |
|---|---|
| AWS Services | AWS Amplify, AWS Lambda, Amazon DynamoDB, Amazon SNS |
| Backend | Python 3.12, boto3 |
| Frontend | React, TypeScript, Vite |
| Mapping | Leaflet, React Leaflet |
| Testing | pytest , Ruff |
| CI/CD | GitHub Actions |
| AI Coding Tools | OpenAI Codex |
| Image Generation | OpenAI ImageGen |

OpenAI Codex assisted with implementation, debugging, testing, and documentation. OpenAI ImageGen was used to create the original snowy forest background used in the application.