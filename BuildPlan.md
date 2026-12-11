# Hiring Request Tracker + Slack Nudges — Build Plan

## Goal
Finance can see where every hiring request is, who it's waiting on, and nudge the right person to act. The nudges go out in Slack, not as one more dashboard people have to remember to check.

**Pains this addresses:** stuck requests, leaders surprised, FP&A finds out late.

---

## What the data shows
The export is dated 2026-11-04 and has 8 requests.

| Request | Where it is | Problem |
|---|---|---|
| REQ-101 | Approved; everyone notified | None. This is what a request looks like when the process works. |
| REQ-102 | HR, pending 22 days | **Stuck.** Waiting on a department leader since Oct 15 with no reply, and the data doesn't say who that leader is. |
| REQ-103 | Finance, pending 18 days | **Stuck** and a **confidential backfill**. The current employee hasn't been told. |
| REQ-104 | Rejected Oct 29 | **Requester never told.** Only HR was notified. |
| REQ-105 | Approved Oct 27 | **FP&A never told.** The planning model is out of date, and the start date is Dec 8. |
| REQ-106 | Finance, pending 7 days | Internal move that raises the bonus band from 10% to 15%. Getting slow. |
| REQ-107 | HR, pending 2 days | **Missing field:** the ELT/pre-approval answer is blank. |
| REQ-108 | HR, pending 1 day | **Two departments** on the form. Which leader signs off? |

**Pattern:** most failures happen at handoffs and in the final notification, not in the reviews themselves.

---

## Proposed approach
1. **One status view.** Every request is shown with its stage, current owner and days waiting. Stuck requests are flagged.
2. **Automatic nudges.** When a request reaches someone, they get a Slack heads-up. If they haven't responded after **48 hours**, a nudge goes out automatically and repeats every 48 hours until they act. Nobody has to remember to chase.
3. **Email if a nudge is ignored.** If a Slack nudge gets no response within another **48 hours**, an email alert goes out as well, in case Slack is being missed too. The first email goes out at 96 hours, and another follows every 48 hours after each unanswered nudge.
4. **AI-written summary.** Claude writes a short, clear message from **non-sensitive fields only**. The same text is used for Slack and email.
5. **Close the loop.** An approval or rejection automatically notifies the requester, HR and FP&A.

### Workflow (proposed)
Submitted → Leader/ELT sign-off (only if not pre-approved) → HR → Finance → Decision → Notify requester, HR and FP&A

### Privacy rules
- Compensation, the justification text and employee names are **never sent to the model**.
- Names and Slack @mentions are filled in by code **after** Claude writes the message.
- **Confidential backfills:** no AI summary and no team channel. A templated direct message goes only to a restricted list in HR and Finance.
- The model sees only: request ID, role title, request type, stage, days waiting and what action is needed.
- Emails follow the same rules as Slack messages. Confidential emails have a generic subject ("Action needed: REQ-103 (confidential)") with no role title, and go only to the restricted list.

### What gets automated and what stays with people
- **Automated:** routing, a Slack nudge after 48 hours with no response (repeating every 48 hours), an email alert when a nudge goes unanswered for another 48 hours, final notifications, flagging missing fields.
- **Left to people:** the approve or reject decision, comp benchmarking, and when to tell an employee about a backfill.

---

## Proof of concept (30-minute target)
A Streamlit app that reads `data/hiring-request-export.json`. It's built in 7 steps, and each step leaves a working app.

**Files (kept minimal):**
- `logic.py`: all the rules, written as plain functions so they're easy to test.
- `app.py`: the Streamlit screen only. It calls `logic.py`.
- `tests/test_step1.py` to `tests/test_step7.py`: one test file per step.

**Testing approach:** each step's tests are written with that step and must pass before the next step starts. Run them with `.venv/bin/python -m pytest -q`. Every test runs against the real export with Today fixed at 2026-11-04. Tests never call the real Claude API or send real email; both are replaced with fakes.

**How "automatic" is simulated:** a **"Today" date slider** stands in for the clock, starting at the export date, 2026-11-04. When you move it forward, the app works out which Slack nudges and email alerts a scheduler would have sent by then and shows them in a simulated Slack feed and a simulated email outbox. There are no buttons to send them: the 48-hour rules decide.

**Real email for the demo:** every email alert is simulated, except for one **"Send test email"** button. It sends the latest alert to the demo inbox (brentstockton1@gmail.com) through Gmail SMTP, so the interviewers can see a real email arrive. It sends one email per click and never sends on page load. You add three lines to `.env` yourself, so the password never passes through chat:
```
EMAIL_TO=brentstockton1@gmail.com
GMAIL_ADDRESS=<the Gmail account that sends>
GMAIL_APP_PASSWORD=<a Gmail app password, not your normal password>
```

| Step | What it adds | Done when |
|---|---|---|
| 1. Tracker | Loads the data; shows stage, owner, hours waiting and flags | `test_step1.py` passes, and the table matches "What the data shows" above |
| 2. Slack nudges | 48-hour automatic nudges and notifications once a decision is made, using plain templates | All tests so far pass |
| 3. Email alerts | An email alert 48 hours after an unanswered nudge; a simulated outbox; one real test email | All tests so far pass, and the test email arrives |
| 4. AI messages | Claude writes the Slack and email text from redacted fields; confidential requests get a fixed template | All tests so far pass, and one real message reads naturally |
| 5. Demo polish | Summary counts; a "What the model saw" view for each message | All tests pass, and it's ready to walk through in 2 minutes |
| 6. Approval chain handoffs | When a step completes, the next approver is told the same day | All tests pass |
| 7. Review & approve in Slack | A Slack-style screen: review the request, then Approve or Reject, and it moves to the next department | All tests pass, and a click-through HR → Finance → requester and FP&A works |

**Out of scope for the PoC:** a real Slack integration, a real scheduler, real email beyond the single test button, editing the form, authentication, and a database.

---

## What's missing, and where it would come from
| Need | Real source |
|---|---|
| Who approves each step (named people, Slack IDs, email addresses) | HRIS (e.g. Workday or Rippling) org chart, Slack directory, Google Workspace or Microsoft 365 directory |
| A company email sender (not a personal Gmail) | A service account with SendGrid, Amazon SES or Google Workspace |
| Department leader for each team, and a rule for requests that span two departments | HRIS plus an owner list kept by Finance |
| Record of ELT approval (not just "verbal") | An explicit approval step in the new workflow |
| Budget and headcount plan | FP&A planning model or spreadsheet |
| Timestamps for nudges and replies | Stored by the new tool |
| Expected turnaround time per step | Agreed with the Finance lead |

---

## How to measure success
- Median days from submission to decision.
- Number of requests still waiting after a nudge (no response at 48 hours, then at 96 hours).
- Share of decisions where the requester and FP&A were notified within 1 day (target: 100%).
- How often leaders hear about a request only after a decision. This should fall to zero.

---

## Open questions for the Finance lead / VP of AI Engineering
- Who exactly approves at each step? Is it always HR then Finance, or does a leader or ELT member come first?
- Nudges go out after 48 hours with no response. Should it be 48 business hours, so weekends don't count? After how many unanswered nudges should a request escalate to the approver's manager?
- Who is on the restricted list for confidential backfills?
- When a nudge is ignored, should the email go to the same person, or also copy their manager?
- Is Slack approved for this kind of data? Can we post to channels, or only send direct messages?
- What volume do you expect at the peak of planning season?
- Which model or provider is approved, and is there a rule against sending PII?

---

## Build prompts (one step at a time)
For each step: read the summary, paste the prompt, run `.venv/bin/python -m pytest -q`, and move on **only when every test passes**.

The expected numbers below come from the export with Today = 2026-11-04.

---

### Step 1: Tracker
**Summary:** Turn the raw export into a clear status table. For each request it shows where it is, who it's waiting on, how long it's been waiting and what's wrong. This alone answers Finance's first question: where is every request? No AI yet.

> Create `logic.py`, `app.py` and `tests/test_step1.py`. Keep the code minimal.
>
> **logic.py**
> - `load_requests(path)` returns the list of requests.
> - `status(req, today)` returns `stage` (HR, Finance, Approved or Rejected), `owner` (HR, Finance or None), `hours_waiting` (from the current step's `status_since` to Today; None once a decision is made) and `flags`.
> - The flags are:
>   - REQUESTER NOT NOTIFIED: a decision was made but "requester" is not in `notified`.
>   - FP&A NOT NOTIFIED: approved but "fpa" is not in `notified`.
>   - MISSING FIELD: `elt_member_or_preapproved` is null.
>   - MULTI-DEPT: more than one department on the form.
>   - CONFIDENTIAL: `confidential_backfill` is true.
>
> **app.py:** a sidebar "Today" date input (default 2026-11-04) and a table sorted by hours waiting, longest first. Don't show comp or justification.
>
> **tests/test_step1.py** should check that:
> - REQ-102 is with HR and has waited 528 hours.
> - REQ-103 is with Finance, has waited 432 hours and is flagged CONFIDENTIAL.
> - REQ-104 is Rejected and flagged REQUESTER NOT NOTIFIED.
> - REQ-105 is Approved and flagged FP&A NOT NOTIFIED, but not REQUESTER NOT NOTIFIED.
> - REQ-107 is flagged MISSING FIELD.
> - REQ-108 is flagged MULTI-DEPT.
> - REQ-101 has no flags.

---

### Step 2: Automatic 48-hour nudges
**Summary:** Add the rules that make people act. Anyone who hasn't responded within 48 hours gets nudged, and the nudge repeats every 48 hours. When a decision is made, anyone who wasn't told gets told right away, which fixes "FP&A finds out late". Messages are plain templates for now so the rules can be tested on their own.

> Add the nudge rules to `logic.py`, a panel to `app.py`, and `tests/test_step2.py`.
>
> **logic.py**
> - `nudges(req, today)` applies only to pending requests. Nudge N is sent at `status_since` + N×48h, for every one of those times that is on or before Today. Each nudge records `sent_at`, `recipient` and `nudge_number`. The recipient is the owner role, or "Restricted HR/Finance" if the request is CONFIDENTIAL.
> - `notifications(req)` applies only to decided requests. It returns one message per missing party: the requester, and FP&A if approved.
> - `template_message(...)` returns plain text, e.g. "Reminder #3: REQ-102 (Senior Backend Engineer) has waited 6 days for HR review."
>
> **app.py:** a "Simulated Slack" panel listing every nudge and notification, newest first.
>
> **tests/test_step2.py** should check that:
> - REQ-108 (24 hours) has 0 nudges.
> - REQ-107 (exactly 48 hours) has 1 nudge.
> - REQ-102 has 11 nudges and REQ-103 has 9.
> - Every REQ-103 nudge goes to "Restricted HR/Finance".
> - Decided requests (REQ-101, REQ-104, REQ-105) get no nudges.
> - REQ-104 gets a requester notification, REQ-105 gets an FP&A notification, and REQ-101 gets none.
> - With Today = 2026-11-03, REQ-107 has 0 nudges.

---

### Step 3: Email alerts when a nudge is ignored
**Summary:** Approvers are busy and miss messages, so Slack alone isn't enough. If a Slack nudge gets no response within another 48 hours, an email alert goes out too. Emails are simulated in an outbox, plus one button that sends a single real email to the demo inbox so the interviewers can watch it arrive.

> Add the email rules to `logic.py`, an outbox and a test button to `app.py`, and `tests/test_step3.py`.
>
> **logic.py**
> - `email_alerts(req, today)` applies only to pending requests. Email K is sent 48 hours after nudge K if the request is still pending, i.e. at `status_since` + (K+1)×48h, for every one of those times that is on or before Today. Each email records `sent_at`, `recipient`, `subject`, `body` and `alert_number`.
> - The subject looks like "Action needed: REQ-102 (Senior Backend Engineer) waiting 22 days". For CONFIDENTIAL requests the subject is "Action needed: REQ-103 (confidential)", the body is a fixed template, and the recipient is "Restricted HR/Finance".
> - `send_email(subject, body, sender)` sends through `sender`. Pass `sender` in as a parameter so tests can give it a fake. The real sender uses Python's built-in `smtplib` with Gmail SMTP (smtp.gmail.com, port 465), reading `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` and `EMAIL_TO` from `.env`.
>
> **app.py**
> - Add a "Simulated email outbox" panel listing every email alert, newest first.
> - Add one "Send test email" button that sends ONLY the latest email alert to `EMAIL_TO`, and shows success or the error.
> - Never send real email automatically or on page load.
> - If the Gmail settings are missing from `.env`, disable the button and show a short note.
>
> **tests/test_step3.py** should use a fake sender and never send real email. It should check that:
> - REQ-107 (48 hours) has 1 nudge but 0 emails.
> - REQ-102 has 10 emails and REQ-103 has 8.
> - With Today = 2026-11-06, REQ-107 has 1 email.
> - REQ-103's email subject contains "confidential", does not contain "Data Analyst", and goes to "Restricted HR/Finance".
> - Decided requests get no emails.
> - `send_email` calls the fake sender exactly once with the given subject.

---

### Step 4: AI-written messages
**Summary:** Replace the templates with short, friendly messages written by Claude, while protecting sensitive data. The model only ever sees a small set of safe fields. Names are added in code afterward, and confidential backfills never go to the model at all. If the model fails, the template is used instead, so nudges still go out.

> Add the AI step to `logic.py` and `tests/test_step4.py`, and use it in `app.py` for the latest Slack nudge or notification of each request, and as the body of the latest email alert.
>
> **logic.py**
> - `redact(req, today)` returns ONLY request_id, role_title, request_type, stage, hours_waiting, nudge_number, flags and action_needed.
> - `write_message(req, today, client)`:
>   - CONFIDENTIAL requests skip the model and use the template.
>   - Otherwise it calls `claude-haiku-5-5` with the redacted fields and asks for a clear Slack message of 2–3 lines.
>   - It adds the recipient @mention in code after generation.
>   - If the call fails, it falls back to the template.
>   - It returns the message and the payload that was sent.
> - Pass `client` in as a parameter so tests can give it a fake.
>
> **app.py:** create the real client with `load_dotenv(".env")`, and cache results with `st.cache_data`.
>
> **tests/test_step4.py** should use a fake client and never call the real API. It should check that:
> - For every request, the redacted payload has only the allowed keys, and none of the comp, name, justification or notes values appear anywhere in what was sent.
> - REQ-103 never calls the client.
> - When the client raises an error, the template is returned.
> - The recipient mention is in the final message but not in the payload.

---

### Step 5: Demo polish
**Summary:** Make the demo easy to follow. Counts at the top show the size of the problem at a glance. A "What the model saw" view proves to Finance and the VP of AI Engineering exactly what data went to the AI.

> Add `summary(requests, today)` to `logic.py`, update `app.py`, and add `tests/test_step5.py`.
>
> **logic.py:** `summary(requests, today)` returns: total, waiting_on_hr, waiting_on_finance, decided, nudges_sent, emails_sent and missed_notifications.
>
> **app.py:**
> - Show summary metrics at the top.
> - Put the tracker on the left, and Simulated Slack and the email outbox in tabs on the right.
> - Under each AI message, add a "What the model saw" expander showing the payload returned by `write_message`.
>
> **tests/test_step5.py** should check that, with Today = 2026-11-04, the summary is: total 8, waiting_on_hr 3, waiting_on_finance 2, decided 3, nudges_sent 24, emails_sent 20, missed_notifications 2.

---

### Step 6: Approval chain handoffs
**Summary:** Today, when HR finishes, nobody tells Finance: the request just moves, and Finance's first message is a nudge 48 hours later. Now the next person in the chain gets a handoff message the same day the previous step completes. The 48-hour nudges and email alerts follow from there. The chain is one list in code, so a department leader or ELT step can be added once that approver data exists.

> In `logic.py`:
> - Add `CHAIN = [("HR", "hr_step"), ("Finance", "finance_step")]`, matching the export's `current_routing`.
> - Add `handoffs(req)`: for each completed step, send one message to the next step in the chain, dated the day the step completed. Confidential requests go to "Restricted HR/Finance" and hide the role.
> - A handoff counts as a request's latest message only while the request is still waiting at that step.
>
> In `app.py`, show handoffs in Simulated Slack.
>
> **tests/test_step6.py** should check that:
> - REQ-106 gets a Finance handoff on Oct 28.
> - REQ-102, REQ-107 and REQ-108 get none.
> - Exactly 5 requests get a handoff.
> - REQ-103's handoff is restricted and hides the role.
> - REQ-106's first nudge is 48h after its handoff.
> - REQ-101's old handoff isn't resent after approval.
> - On Oct 29 the handoff is what Claude writes for REQ-106.

---

### Step 7: Review and approve in a Slack-style screen
**Summary:** Make the demo feel like the real thing. The app looks like Slack, with a purple sidebar of channels per team. Each request is one message from the Hiring Tracker app. Approvers open **"📄 Review before deciding"** to see the full request (Finance also sees HR's comp), then Approve or Reject with an optional comment. Approving moves the request to the next department. A final decision DMs the requester (with the comment) and tells FP&A. Clicks live in the app session, so the JSON is never changed, and "Reset demo" starts over.

> In `logic.py`, add:
> - `apply_action(req, action, on, comment)`, which returns an updated copy.
> - `review_details(req, today)`: what the approver sees; comp is shown only at the Finance step.
> - `intake(req)`: a "New request" message to HR on submission.
> - A `CHANNELS` map from each recipient to its Slack channel.
> - Decisions made in the app always notify the requester, and FP&A on approval.
> - The comment is added to the requester's DM in code, never sent to the model.
>
> In `app.py`:
> - Slack styling and a channel sidebar.
> - One card per request.
> - The Review panel with Approve, Reject and a comment box.
> - Tracker and Email outbox as tabs.
> - A Reset button.
>
> **tests/test_step7.py** should cover:
> - HR approve → Finance, with HR reminders stopping.
> - Finance approve → requester and FP&A notified.
> - HR reject ends the request.
> - The full chain.
> - The JSON is unchanged.
> - Errors for invalid actions.
> - Channels for every recipient.
> - The intake message.
> - The review shows comp only to Finance, warns on a missing pre-approval, and marks confidential requests.
> - The comment reaches the requester but not the model.
