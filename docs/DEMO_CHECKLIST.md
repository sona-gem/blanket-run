# Demo recording checklist

From the repo root, use `python scripts/seed.py --check` to verify that the
configured DynamoDB tables match the demo fixture. This is read-only and
reports mismatched stock, request keys or counters, and existing claims.

For a shared reset, agree on a reset window with the team and verify the AWS
account, region (`ap-southeast-2`), and table names against the deployed Lambda.
Pause demo writes and capture any test records the team wants to keep. Set
`ALLOW_RESET=1` for the reset command, run `python scripts/seed.py --reset --yes`,
then remove `ALLOW_RESET` and rerun `python scripts/seed.py --check`. For the demo
use the canonical `P1`–`P3`, `S1`–`S3`, `blankets` and `jackets` fixture.
A normal seed adds missing rows, so it cannot remove legacy slug IDs.

Set `API_URL` to the deployed Function URL before running
`python scripts/demo_midroute.py`. The script verifies the fresh state, creates
the claim through `POST /claims`, waits for Enter, edits S1, and prints the
volunteer's runs.

## Exact starting state after reset

- P1, Kottayam Collection Point: blankets **10**, jackets **6**.
- P2, Ettumanoor Drop-off: blankets **24**, jackets **12**.
- P3, Pala Church Hall: blankets **8**, jackets **15**.
- S1, St Mary's Night Shelter: blankets needed **30**, fulfilled **0**, remaining **30**, version **1**; jackets needed **10**, fulfilled **0**, remaining **10**.
- S2, Riverside Care Home: blankets needed **20**, fulfilled **0**, remaining **20**, version **1**; jackets needed **15**, fulfilled **0**, remaining **15**.
- S3, Hope Street Shelter: blankets needed **12**, fulfilled **0**, remaining **12**, version **1**; jackets needed **8**, fulfilled **0**, remaining **8**.
- Claims: **0**; every request has `fulfilled = 0`, `remaining = needed`, and version **1**.

## Segment 1: Overview

**Starting state:** Reset state above. Open the Overview page with no nearest
origin selected.

**Expected numbers:** Kottayam has **10 blankets**; all collection-point
blankets total **42**. The three shelters need **62 blankets** combined; **0**
are delivered or on the way. S1 shows **0 delivered**, **0 claimed**, **30
still needed**.

**10-line recording checklist**

1. Start recording with the app title and role picker visible.
2. Choose Coordinator and continue to the Overview.
3. Show the heading and collection-point list.
4. Point out Kottayam's 10 blankets and 6 jackets.
5. Show P2's 24 blankets and P3's 8 blankets.
6. Show the nearest-to selector without changing its initial value.
7. Show the 0-of-62 blankets delivery summary.
8. Show S1's 30 blankets still needed and the segmented bar.
9. Pause long enough for the 0-of-62 summary and S1's 30 still needed to be read.
10. Open **Map** and choose **Kottayam Collection Point** in **Distance from**.
    Show the three collection points and three shelters, and open a shelter
    marker to show its unmet quantities. Keep the nearest-first list on screen
    for the handoff. Distances are straight-line estimates.

**Person C voiceover**

> “A coordinator can see what each collection point has and what the shelters
> still need. Kottayam has ten blankets ready, and St Mary's needs thirty.
> On the map, choosing Kottayam sorts the shelters by distance, so a volunteer
> can see which ones are closest before choosing a pickup.”

## Double-claim recording

After Person C's overview and map, open two separate Volunteer sessions. In
each, select P1, blankets, S1, and 10 units before either session submits.

1. Keep both sessions visible and check that both **Claim pickup** buttons
   are enabled. Have two operators click together on a countdown. Either
   volunteer can win. Follow the successful volunteer into the next scene.
2. Keep the winning run and the losing stock alert with its suggestion on
   screen. If polling greys out a button before the click, use a fresh fixture
   and repeat before recording the result.
3. Click **Use suggested pickup** on the losing screen to show the fields
   change. Leave that pickup unclaimed so the winning run can carry into the
   mid-route scene.
4. Capture the parallel test output and the passing invariant check from a
   separate clean test run. The eight-request test against ten blankets at
   three per claim should show three successful claims and five
   `STOCK_TOO_LOW` responses when there is no throttling.

> “Both volunteers had seen the same ten blankets. DynamoDB reserved those
> blankets and the shelter's request in one transaction. The second volunteer
> gets another pickup to review.”

For a continuous take, keep the winning volunteer's run and edit S1 to 50 in
the shelter tab. For a separate take, start Segment 2 from its clean fixture.

## Segment 2: Mid-route request change

**Starting state:** Reset state, deployed `POST /claims` available, and a
volunteer named `Demo Volunteer` ready. Run `python scripts/demo_midroute.py`.
It creates a **10 blanket** claim from P1 for S1 and pauses for Enter. Put the
volunteer on screen as en route, then press Enter.

**Expected numbers at each step:**

- After claim: P1 blankets **0**, S1 needed **30**, fulfilled **0**, remaining
  **20**, claimed/open **10**, version **1**.
- After editing: S1 needed **50**, fulfilled **0**, remaining **40**, version
  **2**, `lastChange.from = 30`, `lastChange.to = 50`.
- The volunteer's run has qty **10**, request version **2**, and `changed: true`;
  the banner says the request changed from **30 to 50**. `maxAdjustQty` is
  **10** while P1 stock is empty and S1 has 40 remaining need.
- Overview total blanket need becomes **82**; **10 of 82** blankets are on the
  way or delivered.

**10-line recording checklist**

1. Start with the volunteer's run showing 10 blankets from P1 to S1.
2. Show P1 at 0 blankets after the claim.
3. Leave the volunteer page visible while the shelter editor is opened.
4. Change S1 blankets from 30 to 50.
5. Save the request and show the new needed count.
6. Return to the volunteer page and allow the five-second poll to complete.
7. Show the changed request banner.
8. Read “from 30 to 50” aloud or keep it legible on screen.
9. Show the run still at 10 and the available adjustment input.
10. Show `changed: true` in the printed runs output or the equivalent visible state.

## Segment 3: Closing

**Starting state:** Mid-route change completed: S1 needs **50**, has **0
delivered**, **10 claimed**, **40 remaining**, and version **2**. Do not adjust
or deliver unless the intended ending requires it.

**Expected numbers:** P1 blankets **0**; P2 **24**; P3 **8**. Across shelters,
blankets needed **82**, delivered **0**, claimed/open **10**, and still needed
**72**. S1's current request change remains **30 → 50**.

**10-line recording checklist**

1. Re-establish the updated Overview as the closing screen.
2. Show the 10-of-82 blankets delivery summary.
3. Show S1's updated request and its coverage quantities.
4. Show other shelters still needing 20 and 12 blankets.
5. Show P1 at 0 and P2/P3 with available stock.
6. Keep the nearest-to selector and distances visible if configured.
7. State that the request changed while the volunteer was en route.
8. State that the volunteer can keep or adjust the run.
9. Avoid showing credentials, private URLs, or unrelated desktop notifications.
10. End on the product name and the updated, readable dashboard.

## Five screenshots for the writeup

1. Fresh Overview showing Kottayam's 10 blankets and the 0-of-62 summary.
2. Initial S1 request showing 30 needed and 30 still needed.
3. Volunteer run with the request-change banner reading “from 30 to 50”.
4. Printed `GET /runs` result showing `changed: true`, request version 2, and
   the run quantity.
5. Final Overview showing S1's 50 needed, 10 claimed, 40 remaining, and 10-of-82
   total.

## Recovery

- If the app is not at the initial values, run the read-only seed check and
  follow the shared reset procedure above before reloading.
- If `POST /claims` returns 501 or `NOT_IMPLEMENTED`, stop; the claim-create
  endpoint must be deployed. Do not simulate a claim by editing DynamoDB.
- If the claim succeeds but the banner does not appear, verify the volunteer
  name is exactly `DEMO_VOLUNTEER` (default `Demo Volunteer`), confirm the run
  belongs to that name, then wait one polling interval.
- If a step is interrupted or data is inconsistent, reset and restart the full
  sequence rather than trying to repair counters manually.
- If the API is unreachable, verify `API_URL`, deployment health, and browser
  network connectivity before resetting or recording again.


## Framing and captions

Use the canonical local fixture for rehearsal. Record the final takes once the
hosted fixture and API are verified.

| Time | Owner | Hold on screen |
| --- | --- | --- |
| 0:20–0:42 | C | Overview with the **0 of 62** summary and **Kottayam Collection Point**. Hold on the **10 blankets** row. |
| 0:42–0:59 | C | Scroll to **St Mary's Night Shelter** and hold on **30 still needed** and the labeled coverage bar. |
| 0:59–1:20 | C | On **Map**, set **Distance from** to Kottayam. Keep the markers and nearest-first shelter list visible. |
| 1:20–2:10 | A | Both claim forms and results. Hold the rejected claim and suggested pickup before switching to the parallel-test output. |
| 2:10–2:30 | B | Show S1 changing from **30 to 50**, then keep the banner and the unchanged **10-blanket** pickup visible. |

[Draft subtitles](DEMO_CAPTIONS.srt) follow the planned run of show. Import them
after assembling the edit, retime to the recorded voiceover, and verify the
shelter names and numbers against the take.

## Final video edit

| Time | Owner | Footage |
| --- | --- | --- |
| 0:00–0:20 | D | Introduce the winter donation drive and the coordination problem |
| 0:20–1:20 | C | Overview, shelter needs, and the map |
| 1:20–2:10 | A | Double claim and the suggested alternative, with parallel-test evidence |
| 2:10–2:30 | B | Shelter edits the request and the volunteer sees the change |
| 2:30–3:00 | D | Architecture, AWS console evidence, and close |

Use the architecture slide from [Architecture](ARCHITECTURE.md). Check captions
and the unlisted or public link in a signed-out browser before submission.
