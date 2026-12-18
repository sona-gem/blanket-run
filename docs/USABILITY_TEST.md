# Usability test script

Run this with someone outside the team. Do not explain where to click before
they begin. Use a fresh seeded session and record screen/audio only with the
participant's permission. Observe completion, hesitation, misclicks, wording
they use, and whether they notice confirmations or errors; avoid coaching.

## Task 1: Find stock

**Say:** “Please find how many blankets the Kottayam collection point has.”

**Expected:** On Overview, they find Kottayam Collection Point and report **10
blankets**.

**Watch for:** Do they recognize the collection-points section? Is the item
quantity clear without interpreting the progress bar? Do they confuse the
stock total with the number needed by shelters?

## Task 2: Edit a shelter request

**Say:** “Please change St Mary's Night Shelter's blanket request from 30 to
35.”

**Expected:** On Shelter requests, select St Mary's Night Shelter, enter **35**
for blankets, and save. Needed becomes **35**. The field rejects fractions or a
value below the number already delivered.

**Watch for:** Can they locate the shelter selector and the right item field?
Do they understand that Save request edits need rather than stock? Is an error
shown next to the field, and does it explain how to recover?

## Task 3: See what changed

**Say:** “Please find what changed after the request was edited.”

**Expected:** They find the updated request on Overview or the shelter page and
identify **35 needed**. If an active volunteer run exists, its change banner
states the old and new request quantities.

**Watch for:** Do they notice the updated quantity or change banner without
being told where it is? Can they explain the difference between claimed,
delivered, and still needed? Does the updated state remain understandable with
motion reduced?

## Moderator notes

- Record whether each task was completed without help and the time to complete.
- Note exact phrases participants use when describing quantities and statuses.
- Ask what they expected before any ambiguous action; do not defend the design.
- Log any keyboard, focus, zoom, contrast, or mobile-width barrier as a defect.
- Reset demo data before the next participant.
