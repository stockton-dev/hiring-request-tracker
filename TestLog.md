# Test Log

Run the tests with `.venv/bin/python -m pytest -v`. Today is fixed at the export date, 2026-11-04, and the tests use the real export in `data/`.

| Step | Date | Tests | Result | Total suite |
|---|---|---|---|---|
| 1. Tracker | 2026-12-11 | 7 | ✅ 7 passed | 7 / 7 |
| 2. Slack nudges | 2026-12-11 | 9 | ✅ 9 passed | 16 / 16 |
| 3. Email alerts | 2026-12-11 | 6 | ✅ 6 passed | 22 / 22 |
| 4. AI messages | 2026-12-11 | 6 | ✅ 6 passed (1 test fixed) | 28 / 28 |
| 5. Demo polish | 2026-12-11 | 2 | ✅ 2 passed | 30 / 30 |
| 6. Approval chain handoffs | 2026-12-11 | 8 | ✅ 8 passed (1 bug fixed) | 38 / 38 |
| 7. Review & approve in Slack | 2026-12-11 | 16 | ✅ 16 passed (2 bugs fixed, 1 test updated) | 54 / 54 |
| 8. Escalation + Need more info | 2026-12-11 | 17 | ✅ 17 passed (2 older tests updated, 1 bug fixed) | 71 / 71 |
| 9. Email gatekeeper + digest + inbox sorter | 2026-12-11 | 24 | ✅ 24 passed | 95 / 95 |
| 10. Department leader heads-up | 2026-12-11 | 8 | ✅ 8 passed | 103 / 103 |

---

## Step 1: Tracker (2026-12-11)
**File:** `tests/test_step1.py` · **Result:** ✅ 7 passed in 0.01s

| Test | Checks | Result |
|---|---|---|
| test_req102_stuck_with_hr | REQ-102 is with HR and has waited 528 hours | ✅ |
| test_req103_finance_and_confidential | REQ-103 is with Finance, has waited 432 hours and is flagged CONFIDENTIAL | ✅ |
| test_req104_rejected_requester_not_told | REQ-104 is Rejected and flagged REQUESTER NOT NOTIFIED | ✅ |
| test_req105_approved_fpa_not_told | REQ-105 is Approved and flagged FP&A NOT NOTIFIED (but not REQUESTER NOT NOTIFIED) | ✅ |
| test_req107_missing_field | REQ-107 is flagged MISSING FIELD | ✅ |
| test_req108_multi_dept | REQ-108 is flagged MULTI-DEPT | ✅ |
| test_req101_clean | REQ-101 has no flags | ✅ |

**App check:** the app loaded with no errors (checked headlessly with Streamlit's AppTest). The table matches "What the data shows" in BuildPlan.md, sorted by hours waiting: 528, 432, 168, 48, 24, then the 3 decided requests.

**Fixes made during this step:**
- Hours waiting showed as decimals (528.0). Changed it to show whole numbers.
- Replaced Streamlit's deprecated `use_container_width` setting with `width="stretch"`.

**Notes:** Python 3.9.6.

---

## Step 2: Automatic 48-hour Slack nudges (2026-12-11)
**File:** `tests/test_step2.py` · **Result:** ✅ 9 passed. The full suite passed 16/16 in 0.02s, so Step 1 still passes.

| Test | Checks | Result |
|---|---|---|
| test_req108_under_48_hours_no_nudge | REQ-108 has waited 24 hours, so no nudge yet | ✅ |
| test_req107_exactly_48_hours_one_nudge | REQ-107 is at exactly 48 hours, so it gets 1 nudge | ✅ |
| test_long_waits_nudge_every_48_hours | REQ-102 gets 11 nudges and REQ-103 gets 9 | ✅ |
| test_confidential_nudges_go_to_restricted_list_only | Every REQ-103 nudge goes only to "Restricted HR/Finance" | ✅ |
| test_confidential_nudges_hide_role_title | REQ-103 nudges never say "Data Analyst" | ✅ |
| test_decided_requests_get_no_nudges | REQ-101, REQ-104 and REQ-105 get no nudges | ✅ |
| test_missed_notifications_are_sent | REQ-104 notifies the requester, REQ-105 notifies FP&A, REQ-101 notifies nobody | ✅ |
| test_moving_today_back_removes_nudge | With Today = Nov 3, REQ-107 has no nudge | ✅ |
| test_template_message_text | REQ-102's 3rd nudge reads "Reminder #3: REQ-102 (Senior Backend Engineer) has waited 6 days for HR review." | ✅ |

**App check:** the app loaded with no errors. Simulated Slack shows 26 messages as of Nov 4: 24 nudges plus 2 missed notifications, newest first.

**Changes from the plan:**
- Added two tests that weren't in the plan: confidential nudges hide the role title, and the exact template wording.
- Missed notifications are timestamped at the decision date and only show once Today reaches that date.

**Known limit:** the export has dates but no times, so every nudge time falls on a whole day.

---

## Step 3: Email alerts when a nudge is ignored (2026-12-11)
**File:** `tests/test_step3.py` · **Result:** ✅ 6 passed. The full suite passed 22/22 in 0.02s, so Steps 1–2 still pass.

| Test | Checks | Result |
|---|---|---|
| test_req107_one_nudge_but_no_email_yet | REQ-107 is at 48 hours: it has 1 nudge but 0 emails | ✅ |
| test_long_waits_get_emails | REQ-102 gets 10 emails and REQ-103 gets 8 | ✅ |
| test_req107_first_email_on_nov_6 | With Today = Nov 6, REQ-107 gets its first email | ✅ |
| test_confidential_email_is_generic_and_restricted | REQ-103's subject says "confidential", "Data Analyst" never appears, and it goes only to "Restricted HR/Finance" | ✅ |
| test_decided_requests_get_no_emails | REQ-101, REQ-104 and REQ-105 get no emails | ✅ |
| test_send_email_calls_sender_once | `send_email` calls the fake sender exactly once with the given subject and body | ✅ |

**App check:** the app loaded with no errors. The outbox shows 20 email alerts as of Nov 4, newest first. The "Send test email" button is **disabled**, as intended, because the Gmail settings aren't in `.env` yet.

**Real email:** ⏳ not tested yet. It needs `EMAIL_TO`, `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD` in `.env`. After adding them, click the button once and record the result here.

**Notes:**
- Real sending uses Python's built-in `smtplib`, so no new packages were needed.
- The tests use a fake sender and never send real email.

---

## Step 4: AI-written messages (2026-12-11)
**File:** `tests/test_step4.py` · **Result:** ✅ 6 passed. The full suite passed 28/28 in 0.02s, so Steps 1–3 still pass.

| Test | Checks | Result |
|---|---|---|
| test_redacted_payload_has_only_allowed_keys | For all 8 requests, the payload has exactly the 8 allowed fields | ✅ |
| test_no_sensitive_values_reach_the_model | For all 8 requests, no comp, requester name, justification, HR notes or Finance comments appear in what's sent to the model | ✅ |
| test_confidential_never_calls_the_model | REQ-103 makes no model call and uses the template | ✅ |
| test_model_failure_falls_back_to_template | If the API errors, REQ-102 still gets "Reminder #11…" | ✅ |
| test_mention_added_after_generation | REQ-104's message is "@Jonah Pike …", and neither "@Jonah" nor "Jonah Pike" is in what was sent | ✅ (after fix) |
| test_nothing_due_returns_none | REQ-101 (done) and REQ-108 (under 48h) get no message | ✅ |

The tests use a fake client, so they never call the real API. The fake's reply starts with a thinking block, the way real replies do.

**Issues found and fixed:**
1. **Test too strict (1st run: 27 passed, 1 failed).** The mention test checked that no "@" at all was sent, but the system prompt itself says "Do not add … @mentions". That wasn't a leak. Fixed the test to check for the actual mention, "@Jonah".
2. **AI silently fell back to the template for 3 of 5 requests.** This was found by running the real app, not by the unit tests. `claude-haiku-5-5` thinks by default, so the first content block is a thinking block, and with `max_tokens=200` the thinking used up the budget and cut the reply off. Fixed:
   - `max_tokens` raised to 1024, and `effort` set to `"low"`.
   - Text is now read only from the `text` blocks.
   - Anything other than a clean `end_turn` falls back to the template.
   - The fake client now returns a thinking block too, so tests match real responses.
3. **Wording.** Times came out in hours ("528 hours"), and the requester was told to "let the requester know". Fixed the instructions to Claude (address the reader as "you", give times in days) and the `action_needed` text for requester notifications.

**Real AI check (live calls to claude-haiku-5-5, Today = Nov 4):** the app loaded with no errors. 5 messages were written by Claude and REQ-103 used the template. Examples:
- REQ-102 → @HR: "…has been waiting at the HR step for 22 days (528 hours) and needs your review. Please approve or reject it when you can."
- REQ-104 → @Jonah Pike: "Your request REQ-104 for a new Support Engineer role has been rejected by Finance. No action is needed from you on this request."

**Known limit:** the AI wording varies from run to run. Unit tests cover the rules (what's sent, fallbacks, mentions), not the exact wording.

---

## Step 5: Demo polish (2026-12-11)
**File:** `tests/test_step5.py` · **Result:** ✅ 2 passed. The full suite passed 30/30 in 0.02s, so Steps 1–4 still pass.

| Test | Checks | Result |
|---|---|---|
| test_summary_counts_on_export_date | On Nov 4 the summary is: total 8, waiting_on_hr 3, waiting_on_finance 2, decided 3, nudges_sent 24, emails_sent 20, missed_notifications 2 | ✅ |
| test_summary_moves_with_today | On Nov 6: nudges go up by 5 (one per pending request) and emails by 4 (REQ-108 is only at 72h, so it has no email yet) | ✅ |

**Caught before running:** I first wrote the Nov 6 email count as +5, then corrected it to +4 by working through the 96-hour rule for REQ-108.

**App check (headless, real AI):** no errors. 7 metrics show the values above, and there are 2 tabs (Simulated Slack and Email outbox). 5 "What the model saw" panels appear, one per Claude-written message, and REQ-103 shows "🔒 Confidential: nothing was sent to the model."

**Visual check (browser at 1440×900):**
- The layout works: summary counts across the top, the tracker on the left, and Slack and email in tabs on the right.
- Opening "What the model saw" for REQ-102 shows only the 8 allowed fields.
- **Fixed:** the Flags column was cut off at laptop width, so I moved it ahead of Type. I also shortened the "Missed notifications fixed" label to "Missed notices sent".

**Note:** the browser pane's launcher can't read files on the Desktop (a macOS privacy setting), so the app was started from the shell instead.

---

## Step 6: Approval chain handoffs (2026-12-11)
**Why:** when HR finished, nobody told Finance. Finance's first message was a nudge 48 hours later. Now the next approver gets a handoff message the same day the previous step completes.

**File:** `tests/test_step6.py` · **Result:** ✅ 8 passed. The full suite passed 38/38 in 0.03s, so Steps 1–5 still pass.

| Test | Checks | Result |
|---|---|---|
| test_chain_matches_the_export_routing | The chain is HR → Finance, matching the export's `current_routing` | ✅ |
| test_hr_complete_hands_off_to_finance_same_day | REQ-106: HR completed Oct 28, and Finance gets a handoff dated Oct 28 | ✅ |
| test_hr_still_pending_means_no_handoff | REQ-102, REQ-107 and REQ-108 are still with HR, so no handoff | ✅ |
| test_every_request_past_hr_gets_one_handoff | Exactly REQ-101, 103, 104, 105 and 106 get one handoff each | ✅ |
| test_confidential_handoff_is_restricted_and_hides_role | REQ-103's handoff goes to "Restricted HR/Finance" and never says "Data Analyst" | ✅ |
| test_finance_nudge_clock_starts_at_handoff | REQ-106's first Finance nudge is exactly 48h after its handoff | ✅ |
| test_old_handoff_not_resent_after_decision | REQ-101 is approved: its old handoff isn't treated as due, and the model isn't called | ✅ |
| test_handoff_is_the_latest_message_before_any_nudge | On Oct 29 REQ-106 has no nudge yet, so Claude writes the handoff to @Finance | ✅ |

**Bug caught by an earlier step's test:** on the first run, `test_step4::test_nothing_due_returns_none` failed (36 passed, 1 failed). The new handoff made REQ-101's Oct 9 handoff its "latest message", so Claude would have asked Finance to review a request that was already approved. **Fixed:** a handoff only counts as the latest message while the request is still waiting at that step. I added `test_old_handoff_not_resent_after_decision` so this can't come back.

**App check (browser):** Simulated Slack now shows 31 messages as of Nov 4 (26 before, plus 5 handoffs). For example: "Handoff: REQ-106 (Staff Engineer) was completed by HR and is now waiting for your Finance review." REQ-103's handoff reads "(confidential)".

**Known limit:** the export only records HR and Finance steps. A department leader or ELT step can be added as one line in `CHAIN`, but it needs approver data the export doesn't have (e.g. from the HRIS).

---

## Step 7: Review and approve in a Slack-style screen (2026-12-11)
**Why:** the screen was confusing and there was no way to approve. Now the app looks like Slack. Approvers **review the full request first** and then Approve or Reject inside that review. Approving moves the request to the next department.

**What was built:**
- **Slack look:** purple workspace sidebar with channels (`#hr-approvals`, `#finance-approvals`, `#fpa-planning`, `#restricted-hr-finance`, `Requester DMs`). The (n) next to a channel is how many requests are waiting for a decision there. Each request shows as one app message, with older ones counted ("🔁 11 earlier messages"). Requests that have moved on are folded under "Earlier messages".
- **📄 Review before deciding:** shows requester, department(s), role, type, product line, target start, ELT/pre-approval (⚠️ if blank), justification, submitted date and a 🔒 note on confidential backfills. Finance also sees HR's comp range, bonus target and notes. Approve, Reject and an optional comment are inside the review.
- **Routing:**
  - HR Approve → handoff to `#finance-approvals`, HR reminders stop, and Finance's 48h clock starts.
  - HR Reject → ends the request and DMs the requester.
  - Finance Approve → DMs the requester and posts to `#fpa-planning`.
  - The comment is added to the requester's DM by code, never sent to Claude.
- **New request message** to HR on submission, so a request under 48h old (REQ-108) still shows up for HR.
- **The JSON is never changed.** Clicks are kept in the app session, and "↺ Reset demo" clears them.

**File:** `tests/test_step7.py` · **Result:** ✅ 16 passed. The full suite passed 54/54 in 0.04s.

| Test | Checks | Result |
|---|---|---|
| test_hr_approve_sends_to_finance | REQ-102 approved by HR → stage Finance, 0h waiting, handoff to Finance dated Today | ✅ |
| test_hr_approve_stops_hr_nudges_and_starts_finance_clock | HR's 11 reminders stop; Finance gets its first nudge 48h later | ✅ |
| test_finance_approve_closes_and_notifies_requester_and_fpa | REQ-106 approved → Approved; the requester and FP&A are notified the same day | ✅ (after fix) |
| test_decisions_in_slack_are_not_flagged_as_missed | Decisions made in the app don't get "NOT NOTIFIED" flags | ✅ |
| test_hr_reject_ends_request_without_handoff | REQ-107 rejected by HR → Rejected, no handoff, requester told "rejected by HR" | ✅ |
| test_confidential_reject_hides_role | REQ-103's rejection notice never says "Data Analyst" | ✅ (after fix) |
| test_full_chain_hr_then_finance | REQ-108: HR approve, then Finance approve → Approved, requester and FP&A notified | ✅ |
| test_original_request_is_not_changed | Approving returns a copy; the loaded JSON data is unchanged | ✅ |
| test_cannot_act_on_decided_or_unknown | Approving an already-approved request, or an unknown action, raises an error | ✅ |
| test_every_recipient_has_a_channel | Every recipient maps to a Slack channel | ✅ |
| test_new_request_goes_to_hr_on_submission | REQ-108 → HR on Nov 3; confidential REQ-103 → restricted channel, role hidden | ✅ |
| test_hr_review_shows_the_form_but_not_comp | HR's review shows the role and justification, without the comp section | ✅ |
| test_finance_review_adds_hr_comp | Finance's review shows "$95,000 – $120,000" and "20%" for REQ-105 | ✅ |
| test_review_warns_on_missing_preapproval | REQ-107's blank pre-approval shows ⚠️ | ✅ |
| test_confidential_review_is_marked | REQ-103's review has the 🔒 Confidential line | ✅ |
| test_reject_comment_reaches_requester_not_model | The approver's comment is in the requester's DM but not in the model payload | ✅ |

**Bugs found and fixed:**
1. **Decision notices skipped the requester (2 tests failed on the first run).** REQ-106 and REQ-103 already list "requester" in the export's `notified` field, from before any decision, so the requester wasn't told about the new decision. **Fixed:** decisions made in the app always notify the requester, plus FP&A on approval.
2. **HR channel showed 3 waiting but only 2 buttons** (found in the headless app check). REQ-108 is under 48h, so it had no nudge and no card. **Fixed:** a "New request" message goes to HR on submission.
3. **Layout (found in the browser):** old messages cluttered `#hr-approvals`, so they're now folded under "Earlier messages". The "Reset demo" text was white on white, so it's now purple.

**Earlier test updated on purpose:** `test_step4::test_mention_added_after_generation` now expects REQ-104's requester DM to end with Finance's export comment ("Comment: Over budget for Q4. Revisit in Q1."). It also checks that the comment is **not** in what was sent to Claude.

**App check:**
- **Headless click-through:** HR review → Approve REQ-102 → it appears in `#finance-approvals` with a Finance review that includes comp → Approve with the comment "Approved for the Q1 hiring plan." Then Ravi Menon's DM reads "Decision: REQ-102 (Senior Backend Engineer) was approved by Finance. Comment: Approved for the Q1 hiring plan.", and `#fpa-planning` gets "update the planning model".
- **Browser:** approving REQ-102 moved it out of HR (HR 3 → 2, Finance 1 → 2). Slack nudges dropped from 24 to 13 and emails from 20 to 10, because REQ-102's HR reminders stopped. The review panel shows all the form fields.

---

## Step 8: Escalation and "Need more info" (2026-12-11)

**What it does**
- **Escalation:** the approver gets 3 Slack reminders and 2 emails. From reminder #4 (8 days) on, the reminder and email go to their manager instead: Head of People for HR, CFO for Finance. The card stays in the team's channel with `@Head of People` and "⬆️ escalated".
- **Need more info:** a third button in the review. The question goes to the requester's DM, and the approver's clock pauses. When the requester answers, the answer goes back to the approver and their 48-hour clock restarts from that day. The requester gets reminders while it's waiting on them, but is never escalated.
- **Real email:** the Email tab sends the chosen alert from your Gmail, one per click, only to addresses in `EMAIL_TO` / `EMAIL_ALLOWLIST`. That way, visitors to the public demo can't send email from your account to anyone.
- **Privacy:** the question and answer are added by code and never sent to the model (tested).

**Tests (15 new):** the first 3 reminders go to the owner; #4 escalates to Head of People; Finance escalates to the CFO; emails 1–2 go to the owner and 3+ to the manager; confidential escalations hide the role; the escalation mentions the manager; Need more info moves the request to the requester; the approver's clock pauses; a reply restarts it; the Q&A shows in the review; the Q&A never reaches the model; a confidential answer goes to the restricted channel; no decision while waiting on the requester; a question is required; email only goes to allowed addresses.

**Updated older tests (expected, from the new rule):**
- Step 4: REQ-102's reminder #11 is now an escalation to `@Head of People`.
- Step 5: the summary has 2 new counts, escalations = 14 (REQ-102: 8, REQ-103: 6) and waiting on requester = 0.

**Visitor test emails (added later):** visitors can type their own address to receive the alert. The text is fixed (the tracker alert plus a "this is a demo" footer), with a limit of 3 per visitor and 20 per day, and the address must be valid. 2 tests: invalid addresses are rejected, and the footer is added. Bug fixed: an empty address fell back to EMAIL_TO instead of being rejected. A headless check with a fake mail server showed a bad address rejected, 3 sent and the 4th blocked.

**Headless click-through:** the escalation card shows. Need more info on REQ-102 makes Waiting on HR go 3 → 2, the question appears in Requester DMs, the answer appears in #hr-approvals and Waiting on HR goes back to 3, then Approve sends it to Finance. Send email is disabled until Gmail is set up.

---

## Final status
## Step 9: Email gatekeeper, daily digest and inbox sorter

- **Outgoing:** each email due today gets one decision: send now, daily digest, hold for a person, or drop, with a reason.
  - Rules decide first: drop if decided, paused or moved on; escalations always send now; confidential requests send now and skip the AI; incomplete forms are held.
  - The AI only decides send now vs. digest, using safe fields only. If it is unsure (under 75%) or unavailable, the email sends now.
- **Daily digest:** one summary email per person for their non-urgent items.
- **Incoming:** code finds the request ID and checks the sender; the AI only judges intent.
  - Results: a suggestion the approver confirms, an automatic status reply, or a person sorts it.
  - Confidential mail is never sent to the AI.
- **Checked in the local preview with the real AI:**
  - Nov 5: 3 escalations sent now, REQ-107 held, REQ-108 put in HR's digest.
  - All 6 sample inbox emails sorted as expected.
  - Confirm approved REQ-106, and the gatekeeper then dropped its queued email.

## Step 10: Department leaders hear about requests up front

- Found in a review against the case study: "Some leaders find out about requests after the fact" was not covered. No department leader was ever told.
- The export shows why:
  - 4 of 8 requests are not pre-approved, 2 are verbal only, and 1 left it blank.
  - REQ-104 and REQ-108 come from Shared Services into other departments.
- New: when a request is submitted, the leader of each department on the form gets a heads-up in #dept-leaders.
  - It shows the pre-approval status, and asks them to confirm unless an ELT member submitted it.
  - Multi-department requests mention every leader. Confidential requests are skipped.
- Checked in the local preview: all 7 non-confidential requests show in #dept-leaders on their submission dates.

- Bug found while re-recording the tutorial: after the channel-jump fix, every second channel click was ignored. Streamlit identifies a radio list by its labels and starting position, and both changed. Replaced it with one button per channel, which Streamlit identifies by key. Tested 6 switches in a row, including one right after an approval.
- Tutorial video re-recorded with a #dept-leaders scene (now 3:00).

✅ **103 / 103 tests passing across all 10 steps.** Still open: ⏳ the real Gmail test email (Step 3), which needs the Gmail settings in `.env`.
