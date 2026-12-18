# Testing Blanket Run

## Backend and frontend checks

From the repository root, install the dev requirements. Run the same commands as GitHub Actions.

~~~powershell
python -m pip install -r backend/requirements-dev.txt
cd backend
ruff check .
ruff format --check .
python -m pytest
cd ../frontend
npm ci
npm run lint
npm run build
~~~

The backend suite covers routing, validation, claim transactions and retries, alternative pickup selection, stock adjustments, request edits, the run lifecycle, SNS, and seed and invariant checks.

## DynamoDB Local scenarios

Open a separate terminal with [DynamoDB Local](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html) installed. Start the disposable in-memory server from its extracted directory.

~~~powershell
java "-Djava.library.path=./DynamoDBLocal_lib" -jar DynamoDBLocal.jar -inMemory -sharedDb -port 8000 -disableTelemetry
~~~

Run the 17 integration scenarios from `backend/`. They create disposable tables on the supplied endpoint.

~~~powershell
$env:DYNAMODB_ENDPOINT = "http://127.0.0.1:8000"
$env:AWS_DEFAULT_REGION = "us-east-1"
python -m pytest tests/test_scenarios.py
Remove-Item Env:\DYNAMODB_ENDPOINT
~~~

## Browser and concurrency checks

| Flow | What to verify |
| --- | --- |
| First visit | Select a role and name. Overview shows Kottayam's 10 blankets and 62 total requested. Each browser session can choose its own volunteer name. |
| Map | Open a marker, select Kottayam, and confirm the shelter list is sorted by straight-line distance. |
| Stock and shelter edits | Add and remove stock. A removal above available stock returns 409. Changing shelter need refreshes the Overview and affected run. |
| Double claim | Two volunteers attempt 10 blankets from P1 for S1. Exactly one succeeds. The other sees a 409 and can load a suggested pickup without claiming it automatically. |
| Mid-route change | Raise S1's blanket request from 30 to 50. The volunteer sees the change after polling. Verify Keep and Adjust with separate runs. |
| Complete or cancel | Confirm delivery and verify fulfilled rises without changing remaining. Confirm cancellation on a different run and verify stock and unmet need are released. |

After Person D supplies the deployed URL and coordinates a clean seed, test the hosted API and UI. Pause other writers before checking the starting fixture and after the load test.

~~~powershell
python scripts/seed.py --check
python scripts/concurrency_test.py --url $env:API_URL --point P1 --item blankets --shelter S1 --qty 3 --n 8 --stock 10
python scripts/invariants.py
~~~

Eight parallel requests for three blankets against ten units should produce three winners when the service can handle the full burst. The script reports Lambda throttling and retryable conflicts separately. The invariant checker uses canonical seed quantities, atomic coordinator stock deltas, and claim rows. After a prior deployment that tracked quantities without `netDelta`, start from a fresh team-approved seed before checking conservation. Reset again before filming.
