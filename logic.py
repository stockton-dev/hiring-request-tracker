"""Rules for the hiring request tracker. Plain functions, no Streamlit, so they're easy to test."""
import json
from datetime import date, timedelta

DATA_PATH = "data/hiring-request-export.json"
EXPORT_DATE = date(2026, 11, 4)
NUDGE_HOURS = 48
RESTRICTED = "Restricted HR/Finance"
# Escalation: the owner gets 3 reminders (and 2 emails). From reminder #4 on, it goes to their manager.
ESCALATE_AFTER = 3
MANAGERS = {"HR": "Head of People", "Finance": "CFO"}


def load_requests(path=DATA_PATH):
    with open(path) as f:
        return json.load(f)["requests"]


def status(req, today):
    """Where the request is, who it's waiting on, how long, and what's wrong."""
    hr, fin = req["hr_step"], req["finance_step"]

    if fin["status"] == "approved":
        stage, owner, since = "Approved", None, None
    elif fin["status"] == "rejected":
        stage, owner, since = "Rejected", None, None
    elif open_question(req):
        # "Need more info": the approver's clock is paused while the requester answers.
        stage, owner, since = "Needs info", "Requester", open_question(req)["asked_on"]
    elif hr["status"] != "complete":
        stage, owner, since = "HR", "HR", hr["status_since"]
    else:
        stage, owner, since = "Finance", "Finance", fin["status_since"]

    hours = (today - date.fromisoformat(since)).days * 24 if since else None

    notified = req["notified"]
    flags = []
    # "Not notified" describes the old email process. Decisions made in the tracker
    # notify everyone automatically, so they don't get these flags.
    if not req.get("decided_in_slack"):
        if stage in ("Approved", "Rejected") and "requester" not in notified:
            flags.append("REQUESTER NOT NOTIFIED")
        if stage == "Approved" and "fpa" not in notified:
            flags.append("FP&A NOT NOTIFIED")
    if req["elt_member_or_preapproved"] is None:
        flags.append("MISSING FIELD")
    if len(req["departments_on_form"]) > 1:
        flags.append("MULTI-DEPT")
    if req["confidential_backfill"]:
        flags.append("CONFIDENTIAL")

    return {"stage": stage, "owner": owner, "hours_waiting": hours, "flags": flags}


def _role(req):
    """Role title, hidden for confidential backfills."""
    return "confidential" if req["confidential_backfill"] else req["role_title"]


def template_message(req, stage, nudge_number):
    days = nudge_number * NUDGE_HOURS // 24
    return (f"Reminder #{nudge_number}: {req['request_id']} ({_role(req)}) "
            f"has waited {days} days for {stage} review.")


def open_question(req):
    """The approver's unanswered "Need more info" question, if any."""
    log = req.get("info_log", [])
    return log[-1] if log and "answered_on" not in log[-1] else None


def route(req, owner):
    """Who a message for this owner goes to (decides the Slack channel)."""
    if owner == "Requester":
        return "Requester"
    return RESTRICTED if req["confidential_backfill"] else owner


def nudges(req, today):
    """Reminders for a pending request: one every 48 hours without a response, up to Today.
    After 3 reminders (and 2 emails) to the approver, the next ones go to their manager."""
    s = status(req, today)
    owner = s["owner"]
    if owner is None:
        return []
    since = today - timedelta(hours=s["hours_waiting"])
    out = []
    for n in range(1, s["hours_waiting"] // NUDGE_HOURS + 1):
        days = n * NUDGE_HOURS // 24
        escalated = owner in MANAGERS and n > ESCALATE_AFTER
        if owner == "Requester":
            step = open_question(req)["step"]
            msg = (f"Reminder #{n}: {step} is still waiting for your answer about "
                   f"{req['request_id']} ({_role(req)}). Asked {days} days ago.")
        elif escalated:
            msg = (f"Escalation: {req['request_id']} ({_role(req)}) has waited {days} days at the "
                   f"{owner} step. The {owner} approver did not respond to {ESCALATE_AFTER} reminders "
                   f"and {ESCALATE_AFTER - 1} emails. Please follow up or decide.")
        else:
            msg = template_message(req, s["stage"], n)
        out.append({
            "request_id": req["request_id"],
            "sent_at": since + timedelta(hours=n * NUDGE_HOURS),
            "recipient": route(req, owner),             # the channel it shows up in
            "to": MANAGERS[owner] if escalated else None,  # who is @mentioned, if not the owner
            "escalated": escalated,
            "nudge_number": n,
            "message": msg,
        })
    return out


def notifications(req):
    """For a decided request, tell anyone who was missed, sent when the decision was made."""
    fin = req["finance_step"]
    if fin["status"] not in ("approved", "rejected"):
        return []
    decided_on = date.fromisoformat(fin["status_since"])
    label = f"{req['request_id']} ({_role(req)})"
    out = []
    # Decisions made in Slack always close the loop; for the export, only the people it missed.
    notified = [] if req.get("decided_in_slack") else req["notified"]
    if "requester" not in notified:
        out.append({"recipient": "Requester",
                    "message": f"Decision: {label} was {fin['status']} by {fin.get('decided_by', 'Finance')}."
                               + _reason(req)})
    if fin["status"] == "approved" and "fpa" not in notified:
        out.append({"recipient": "FP&A",
                    "message": f"Approved: {label}. Please update the planning model."})
    for n in out:
        n.update(request_id=req["request_id"], sent_at=decided_on)
    return out



# ---- Step 6: approval chain handoffs ----

# The order approvers sign off in. From the export's current_routing: ["hr", "finance"].
CHAIN = [("HR", "hr_step"), ("Finance", "finance_step")]


def handoffs(req):
    """When a step is completed, tell the next approver in the chain right away."""
    out = []
    for (name, key), (next_name, _) in zip(CHAIN, CHAIN[1:]):
        step = req[key]
        if step["status"] != "complete":
            break
        out.append({
            "request_id": req["request_id"],
            "sent_at": date.fromisoformat(step["status_since"]),
            "recipient": RESTRICTED if req["confidential_backfill"] else next_name,
            "message": (f"Handoff: {req['request_id']} ({_role(req)}) was completed by {name} "
                        f"and is now waiting for your {next_name} review."),
            "next_step": next_name,
        })
    return out

def email_alerts(req, today):
    """Email when a reminder gets no response for another 48 hours (email K follows reminder K).
    Once escalated, the email goes to the approver's manager instead."""
    sent = nudges(req, today)
    out = []
    for nudge in sent[1:]:  # reminder K+1's time = 48h after reminder K went unanswered
        k = nudge["nudge_number"] - 1
        days = nudge["nudge_number"] * NUDGE_HOURS // 24
        stage = status(req, today)["stage"]
        label = "confidential" if req["confidential_backfill"] else req["role_title"]
        if nudge["escalated"]:
            subject = f"Escalation: {req['request_id']} ({label}) waiting {days} days at {stage}"
            body = (f"{req['request_id']} ({label}) has waited {days} days at the {stage} step. "
                    f"The {stage} approver did not respond to {ESCALATE_AFTER} Slack reminders and "
                    f"{ESCALATE_AFTER - 1} emails, so this is escalated to you. "
                    "Please follow up or decide in the tracker.")
        elif nudge["recipient"] == "Requester":
            subject = f"Your answer is needed: {req['request_id']} ({label})"
            body = (f"{open_question(req)['step']} asked a question about {req['request_id']} "
                    f"{days} days ago and is waiting for your answer. Please reply in the tracker.")
        elif req["confidential_backfill"]:
            subject = f"Action needed: {req['request_id']} (confidential)"
            body = (f"A confidential request ({req['request_id']}) is waiting for your review. "
                    "Details are in the tracker, visible to the restricted HR/Finance list only.")
        else:
            subject = f"Action needed: {req['request_id']} ({req['role_title']}) waiting {days} days"
            body = (f"Slack reminder #{k} about {req['request_id']} ({req['role_title']}) got no response "
                    f"within 48 hours. It has now waited {days} days for {stage} review. "
                    "Please review it in the tracker.")
        out.append({
            "request_id": req["request_id"],
            "sent_at": nudge["sent_at"],
            "recipient": nudge["recipient"],
            "to": nudge["to"] or nudge["recipient"],
            "escalated": nudge["escalated"],
            "alert_number": k,
            "subject": subject,
            "body": body,
        })
    return out


def send_email(subject, body, sender):
    """Send one email through `sender(subject, body)`. Tests pass a fake sender."""
    return sender(subject, body)


def allowed_recipients():
    """Addresses the app may email: EMAIL_TO plus EMAIL_ALLOWLIST (comma-separated).
    A fixed list, so a visitor to the hosted demo can't use your Gmail to email anyone."""
    import os
    raw = [os.getenv("EMAIL_TO", "")] + os.getenv("EMAIL_ALLOWLIST", "").split(",")
    return list(dict.fromkeys(a.strip() for a in raw if a.strip()))


VISITOR_FOOTER = ("\n\n—\nThis is a test alert from the Hiring Request Tracker demo "
                  "(https://hiring-request-tracker.streamlit.app). It was sent because this address "
                  "was entered on the demo page. No action is needed.")


def valid_email(addr):
    import re
    return bool(re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}", addr or ""))


def gmail_sender(subject, body, to=None, visitor=False):
    """Real sender: Gmail SMTP from GMAIL_ADDRESS (app password in GMAIL_APP_PASSWORD).
    `to` defaults to EMAIL_TO and must be on the allowed list, unless a demo visitor typed
    their own address (visitor=True): then it must look valid and a demo footer is added.
    Visitors never choose the text; the app limits how many they can send."""
    import os
    import smtplib
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["From"] = os.environ["GMAIL_ADDRESS"]
    to = (to or "").strip() if visitor else (to or os.environ["EMAIL_TO"]).strip()
    if visitor:
        if not valid_email(to):
            raise ValueError("Please enter a valid email address")
        body += VISITOR_FOOTER
    elif to not in allowed_recipients():
        raise ValueError(f"{to} is not on the allowed recipient list")
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
        smtp.send_message(msg)


# ---- Step 4: AI-written messages ----

MODEL = "claude-haiku-5-5"
ALLOWED_FIELDS = {"request_id", "role_title", "request_type", "stage", "hours_waiting",
                  "nudge_number", "flags", "action_needed"}
SYSTEM_PROMPT = (
    "You write short Slack messages for an internal hiring-request tracker. "
    "Using only the JSON fields given, write a clear, friendly message of 2-3 lines that says "
    "what is needed and from whom (by role). The message is sent directly to the person who must "
    "act, so address them as 'you'. Give waiting time in days (hours / 24). Flags such as "
    "'NOT NOTIFIED' explain why this message is being sent; don't repeat them. Plain text only. "
    "Do not add names, @mentions, greetings, sign-offs or any details that are not in the fields."
)


def _latest(req, today):
    """The most recent message due for a request, and the action it asks for (or None)."""
    sent = nudges(req, today)
    if sent:
        stage = status(req, today)["stage"]
        last = sent[-1]
        if last["recipient"] == "Requester":
            return last, f"Answer the question from the {open_question(req)['step']} approver so they can decide"
        if last["escalated"]:
            return last, (f"Escalated to you, the {stage} approver's manager, after {ESCALATE_AFTER} "
                          f"reminders and {ESCALATE_AFTER - 1} emails got no response. Follow up or decide")
        return last, f"Review and approve or reject at the {stage} step"
    stage = status(req, today)["stage"]
    # A handoff only matters while the request is still waiting at that step.
    live_handoffs = [h for h in handoffs(req) if h["next_step"] == stage]
    sent = sorted((m for m in live_handoffs + notifications(req) if m["sent_at"] <= today),
                  key=lambda m: m["sent_at"])
    if sent:
        n = sent[-1]
        if "next_step" in n:
            return n, f"Review and approve or reject at the {n['next_step']} step"
        if n["recipient"] == "FP&A":
            return n, "Update the planning model with this approved role"
        return n, (f"None. This tells you, the requester, that your request was "
                   f"{req['finance_step']['status']} by {req['finance_step'].get('decided_by', 'Finance')}")
    return None, None


def redact(req, today):
    """The ONLY fields the model is allowed to see. No comp, names, justification or notes."""
    s = status(req, today)
    item, action = _latest(req, today)
    return {
        "request_id": req["request_id"],
        "role_title": req["role_title"],
        "request_type": req["request_type"],
        "stage": s["stage"],
        "hours_waiting": s["hours_waiting"],
        "nudge_number": item.get("nudge_number") if item else None,
        "flags": s["flags"],
        "action_needed": action,
    }


def _mention(req, recipient):
    """Added in code after generation, so names never go to the model."""
    if recipient == "Requester":
        return "@" + req["requester"]["name"]
    return "@" + recipient


def write_message(req, today, client):
    """Latest message for a request. Returns None if nothing is due.
    Confidential requests and model failures use the template."""
    item, _ = _latest(req, today)
    if item is None:
        return None
    payload = None
    text, source = item["message"], "template"
    if not req["confidential_backfill"]:
        payload = redact(req, today)
        try:
            resp = client.messages.create(
                model=MODEL, max_tokens=1024, system=SYSTEM_PROMPT,
                output_config={"effort": "low"},  # short message: little thinking needed
                messages=[{"role": "user", "content": json.dumps(payload)}],
            )
            # The reply may start with a thinking block; take only the text blocks.
            ai_text = "".join(b.text for b in resp.content if b.type == "text").strip()
            if resp.stop_reason == "end_turn" and ai_text:
                text, source = ai_text, "ai"
        except Exception:
            pass  # fall back to the template so the nudge still goes out
    return {
        "request_id": req["request_id"],
        "sent_at": item["sent_at"],
        "recipient": item["recipient"],
        "message": f"{_mention(req, item.get('to') or item['recipient'])} {text}"
                   + (_reason(req) if source == "ai" and item["recipient"] == "Requester" else ""),
        "payload": payload,
        "source": source,
    }


# ---- Step 5: summary counts ----

def summary(requests, today):
    """Headline numbers for the top of the app."""
    stages = [status(r, today)["stage"] for r in requests]
    return {
        "total": len(requests),
        "waiting_on_hr": stages.count("HR"),
        "waiting_on_finance": stages.count("Finance"),
        "decided": stages.count("Approved") + stages.count("Rejected"),
        "nudges_sent": sum(len(nudges(r, today)) for r in requests),
        "emails_sent": sum(len(email_alerts(r, today)) for r in requests),
        "escalations": sum(n["escalated"] for r in requests for n in nudges(r, today)),
        "waiting_on_requester": stages.count("Needs info"),
        "missed_notifications": sum(
            1 for r in requests for n in notifications(r) if n["sent_at"] <= today),
    }



# ---- Step 7: approving and rejecting from Slack ----

CHANNELS = {
    "HR": "#hr-approvals",
    "Finance": "#finance-approvals",
    "FP&A": "#fpa-planning",
    "Leaders": "#dept-leaders",
    RESTRICTED: "#restricted-hr-finance",
    "Requester": "Requester DMs",
}


def channel_for(recipient):
    return CHANNELS[recipient]


def apply_action(req, action, on, comment=None):
    """Act on the step the request is waiting on, as of date `on`:
    approve / reject / info (ask the requester a question) / reply (requester answers).
    Returns an updated copy; the original (and the JSON file) is never changed."""
    import copy

    if action not in ("approve", "reject", "info", "reply"):
        raise ValueError(f"Unknown action: {action}")
    owner = status(req, on)["owner"]
    if owner is None:
        raise ValueError(f"{req['request_id']} is already decided")

    r = copy.deepcopy(req)
    d = on.isoformat()
    hr, fin = r["hr_step"], r["finance_step"]

    if action == "reply":
        if owner != "Requester":
            raise ValueError(f"{req['request_id']} has no open question")
        q = open_question(r)
        q.update(answer=comment or "", answered_on=d)
        # The approver's 48-hour clock restarts from the answer, so they aren't counted as late.
        (hr if q["step"] == "HR" else fin)["status_since"] = d
        return r
    if owner == "Requester":
        raise ValueError(f"{req['request_id']} is waiting for the requester's answer")
    if action == "info":
        if not comment:
            raise ValueError("Type a question for the requester")
        r.setdefault("info_log", []).append({"step": owner, "question": comment, "asked_on": d})
        return r

    if owner == "HR" and action == "approve":
        hr.update(status="complete", status_since=d)     # hand off to Finance
        fin.update(status="pending", status_since=d)
    elif owner == "HR":
        hr.update(status="rejected", status_since=d)     # stops here; no handoff
        fin.update(status="rejected", status_since=d, decided_by="HR")
    else:
        fin.update(status="approved" if action == "approve" else "rejected",
                   status_since=d, decided_by="Finance")
    if comment:
        fin["comments"] = comment          # shown to the requester; never sent to the model
    r["decided_in_slack"] = True
    return r


def info_messages(req):
    """'Need more info' questions to the requester, and their answers back to the approver.
    The question and answer are added in code and never sent to the model."""
    out = []
    label = f"{req['request_id']} ({_role(req)})"
    for q in req.get("info_log", []):
        out.append({
            "request_id": req["request_id"],
            "sent_at": date.fromisoformat(q["asked_on"]),
            "recipient": "Requester",
            "message": (f"{q['step']} needs more information about {label} before deciding. "
                        f"Question: {q['question']} The {q['step']} review clock is paused until you answer."),
        })
        if "answered_on" in q:
            out.append({
                "request_id": req["request_id"],
                "sent_at": date.fromisoformat(q["answered_on"]),
                "recipient": route(req, q["step"]),
                "message": (f"The requester answered your question about {label}: {q['answer']} "
                            "Your 48-hour review clock restarts today."),
            })
    return out


def intake(req):
    """When the form is submitted, the first approver in the chain is told right away."""
    first = CHAIN[0][0]
    return [{
        "request_id": req["request_id"],
        "sent_at": date.fromisoformat(req["submitted_at"]),
        "recipient": RESTRICTED if req["confidential_backfill"] else first,
        "message": (f"New request: {req['request_id']} ({_role(req)}, {req['request_type']}) "
                    f"was submitted and is waiting for your {first} review."),
    }]



def _reason(req):
    """The approver's comment, added in code to the requester's notice (never sent to the model)."""
    c = req["finance_step"].get("comments")
    return f" Comment: {c}" if c else ""


def review_details(req, today):
    """What the approver sees before deciding. Shown in their channel only; never sent to the model."""
    hr = req["hr_step"]
    owner = status(req, today)["owner"]
    pre = {"elt_member": "ELT member", "preapproved_verbal": "Pre-approved (verbal)",
           "no": "No"}.get(req["elt_member_or_preapproved"], "⚠️ Not answered on the form")
    rows = [
        ("Requester", f"{req['requester']['name']} ({req['requester']['team']})"),
        ("Department(s)", ", ".join(req["departments_on_form"])),
        ("Role", req["role_title"]),
        ("Request type", req["request_type"].replace("_", " ")),
        ("Product line", req["product_line"]),
        ("Target start", req["target_start_date"]),
        ("ELT / pre-approval", pre),
        ("Justification", req["justification"]),
        ("Submitted", req["submitted_at"]),
    ]
    if req["confidential_backfill"]:
        rows.append(("Confidential", "🔒 Backfill: the current employee has not been told"))
    for q in req.get("info_log", []):
        rows.append((f"Asked by {q['step']} ({q['asked_on']})", q["question"]))
        if "answered_on" in q:
            rows.append((f"Requester's answer ({q['answered_on']})", q["answer"]))
    if owner == "Finance":
        lo, hi = hr["comp_range_low_usd"], hr["comp_range_high_usd"]
        rows += [
            ("Comp range (from HR)", f"${lo:,} – ${hi:,}" if lo and hi else "No new benchmarking"),
            ("Bonus target", f"{hr['bonus_target_pct']}%" if hr["bonus_target_pct"] is not None else "—"),
            ("HR notes", hr["notes"] or "—"),
        ]
    return rows


# ---- Step 9: email gatekeeper (outgoing) + inbox sorter (incoming) ----
# Rules decide anything that must be exact. AI only judges grey areas, and its answer is
# checked: if it's unclear, unsure or unavailable, the safe default is used.

import re

DIGEST_HOUR = "9:00"
MIN_CONFIDENCE = 0.75
URGENCY_PROMPT = (
    "You decide whether a hiring-tracker reminder email should go out now, or wait for the "
    "approver's daily digest (one summary email at 9:00). Send now when waiting longer could "
    "hurt: the target start date is close (about 30 days or less), it has waited 6+ days, or "
    "several reminders were ignored. Otherwise the digest is fine. Use only the JSON fields given. "
    'Reply with JSON only: {"decision": "send_now" or "digest", "reason": "<one short sentence>", '
    '"confidence": <0 to 1>}'
)
INTENT_PROMPT = (
    "You sort replies sent to a hiring-request tracker inbox. Read the email and say what the "
    "sender wants. intent is one of: approve (they approve the request), reject (they turn it "
    "down), question (an approver needs more information before deciding), answer (the requester "
    "answers a question they were asked), status (asking where the request is), other (anything "
    "else, or unclear). Judge only the text; do not guess. "
    'Reply with JSON only: {"intent": "...", "reason": "<one short sentence>", "confidence": <0 to 1>}'
)
INTENTS = {"approve", "reject", "question", "answer", "status", "other"}


def _ask_json(client, system, payload):
    """One model call that must return a JSON object. Returns None if anything is off."""
    try:
        resp = client.messages.create(
            model=MODEL, max_tokens=1024, system=system, output_config={"effort": "low"},
            messages=[{"role": "user", "content": json.dumps(payload)}])
        text = "".join(b.text for b in resp.content if b.type == "text")
        m = re.search(r"\{.*\}", text, re.S)
        if resp.stop_reason != "end_turn" or not m:
            return None
        out = json.loads(m.group(0))
        out["confidence"] = float(out.get("confidence", 0))
        return out
    except Exception:
        return None


def ai_urgency(payload, client):
    """AI: send now or digest? Returns a checked answer, or None to use the safe default."""
    out = _ask_json(client, URGENCY_PROMPT, payload)
    if not out or out.get("decision") not in ("send_now", "digest"):
        return None
    return out


def ai_intent(subject, body, client):
    """AI: what does this incoming email want? Returns a checked answer, or None."""
    out = _ask_json(client, INTENT_PROMPT, {"subject": subject, "body": body})
    if not out or out.get("intent") not in INTENTS:
        return None
    return out


def _email_to(req, owner, escalated):
    if escalated:
        return MANAGERS[owner]
    return req["requester"]["name"] if owner == "Requester" else route(req, owner)


def gatekeep(requests, base_requests, today, urgency=lambda payload: None):
    """Today's emails, each with a decision: send_now / digest / hold / drop, and a reason.
    A request gets an email today if a reminder is overdue (48h+ with no response).
    `base_requests` is what the scheduler originally queued from; if a queued email no longer
    applies (decided, paused, moved on), it's dropped. `urgency(payload)` is the AI check."""
    base = {r["request_id"]: r for r in base_requests}
    out = []
    for req in requests:
        rid = req["request_id"]
        s = status(req, today)
        sent = nudges(req, today)
        queued = bool(nudges(base[rid], today)) if rid in base else False
        if not sent:
            if not queued:
                continue  # nothing due either way
            bs = status(base[rid], today)
            # Rule: a queued email that no longer applies is dropped, with the reason.
            if s["owner"] is None:
                decided = req["finance_step"]
                reason = f"Already {s['stage'].lower()} on {decided['status_since']}, so no reminder is needed."
            elif s["owner"] == "Requester":
                reason = f"Paused: waiting for the requester to answer {open_question(req)['step']}'s question."
            else:
                reason = f"Moved on: now at the {s['stage']} step, and no reminder is due there yet."
            out.append({"request_id": rid, "to": _email_to(base[rid], bs["owner"], False),
                        "stage": bs["stage"], "days_waiting": bs["hours_waiting"] // 24,
                        "decision": "drop", "reason": reason, "source": "rules", "escalated": False,
                        "payload": None})
            continue

        last = sent[-1]
        days = s["hours_waiting"] // 24
        start_in = (date.fromisoformat(req["target_start_date"]) - today).days
        item = {"request_id": rid, "to": _email_to(req, s["owner"], last["escalated"]),
                "stage": s["stage"], "days_waiting": days, "escalated": last["escalated"],
                "reminders": last["nudge_number"], "start_in": start_in, "payload": None}
        if last["escalated"]:
            item.update(decision="send_now", source="rules",
                        reason=f"Escalated to the {MANAGERS[s['owner']]} after {ESCALATE_AFTER} ignored reminders. "
                               "Escalations always send right away.")
        elif req["confidential_backfill"]:
            item.update(decision="send_now", source="rules",
                        reason="Confidential: sent on its own to the restricted list only. Nothing goes to the AI.")
        elif "MISSING FIELD" in s["flags"]:
            item.update(decision="hold", source="rules",
                        reason="The form is missing the ELT / pre-approval answer. Held so a person can fix "
                               "the form before the approver is chased.")
        else:
            payload = {"request_id": rid, "request_type": req["request_type"], "stage": s["stage"],
                       "days_waiting": days, "reminders_ignored": last["nudge_number"],
                       "days_until_target_start": start_in}
            item["payload"] = payload
            ai = urgency(payload)
            if ai is None:
                item.update(decision="send_now", source="fallback",
                            reason="AI check unavailable, so it sends now as normal (safe default).")
            elif ai["confidence"] < MIN_CONFIDENCE:
                item.update(decision="send_now", source="fallback",
                            reason=f"AI wasn't sure ({ai['confidence']:.0%}), so it sends now (safe default).")
            else:
                item.update(decision=ai["decision"], source="ai", reason=ai.get("reason", ""))
        out.append(item)
    order = {"send_now": 0, "hold": 1, "digest": 2, "drop": 3}
    return sorted(out, key=lambda i: (order[i["decision"]], i["request_id"]))


def digests(decisions, requests, today):
    """One summary email per person, combining their 'digest' items. Also lists their other
    open requests that aren't overdue yet, so the digest is a full picture of their queue."""
    by_to = {}
    for d in decisions:
        if d["decision"] == "digest":
            by_to.setdefault(d["to"], []).append(d)
    out = []
    for to, items in by_to.items():
        listed = {i["request_id"] for i in items}
        also = []
        for r in requests:
            s = status(r, today)
            if s["owner"] and r["request_id"] not in listed and _email_to(r, s["owner"], False) == to:
                also.append((r, s))
        req_by_id = {r["request_id"]: r for r in requests}
        lines = [f"Good morning. {len(items)} hiring request(s) are overdue for your review:", ""]
        for i in items:
            r = req_by_id[i["request_id"]]
            lines.append(f"- {i['request_id']} ({_role(r)}): {i['stage']} step, waiting {i['days_waiting']} days, "
                         f"target start {r['target_start_date']}")
        if also:
            lines += ["", "Also waiting on you:"]
            lines += [f"- {r['request_id']} ({_role(r)}): {s['stage']} step, waiting {s['hours_waiting'] // 24} days"
                      for r, s in also]
        lines += ["", "Please review them in the tracker. Urgent items are always emailed right away."]
        out.append({"to": to, "items": items, "also": [r["request_id"] for r, _ in also],
                    "subject": f"Daily digest: {len(items)} hiring request(s) waiting on you ({to})",
                    "body": "\n".join(lines), "sent_at": f"{today} {DIGEST_HOUR}"})
    return out


# Who an email is from. A real system checks the sender against the company directory;
# here it's a fixed list. The AI never decides who someone is.
APPROVER_ADDRESSES = {"hr.approver@company.com": "HR", "finance.approver@company.com": "Finance"}


def requester_address(req):
    return req["requester"]["name"].lower().replace(" ", ".") + "@company.com"


def sample_inbox(today):
    """Replies that arrived in the tracker's inbox today (demo data)."""
    mails = [
        ("finance.approver@company.com", "Re: Action needed: REQ-106",
         "Numbers look fine to me. Approved, go ahead."),
        ("hr.approver@company.com", "Re: REQ-107",
         "Before I sign off: was this role pre-approved by an ELT member? The form left it blank."),
        ("ravi.menon@company.com", "Any update on REQ-102?",
         "Hi, just checking where my request is. It's been a few weeks."),
        ("dev.rao@company.com", "REQ-108",
         "Approved REQ-108, please move it along to Finance."),
        ("finance.approver@company.com", "REQ-103 thoughts",
         "Let's talk about this backfill on Thursday before deciding."),
        ("events@company.com", "Team lunch on Friday",
         "Pizza in the kitchen at noon. Reply if you have dietary needs."),
    ]
    return [{"id": f"m{i}", "from": f, "subject": s, "body": b, "received": today}
            for i, (f, s, b) in enumerate(mails, 1)]


def triage(mail, requests, today, intent=lambda subject, body: None):
    """Sort one incoming email. Returns a suggestion the right person confirms with one click,
    an automatic status reply, or 'person' (a human looks at it), always with a reason.
    The AI only reads the email's text to judge intent; code checks the request and the sender."""
    out = {"id": mail["id"], "request_id": None, "intent": None, "confidence": None,
           "decision": "person", "action": None, "source": "rules", "reply": None}
    ids = sorted(set(re.findall(r"REQ-\d{3}", mail["subject"] + " " + mail["body"])))
    by_id = {r["request_id"]: r for r in requests}
    if not ids:
        return {**out, "reason": "No request ID (like REQ-104) found, so it isn't about a hiring request."}
    if len(ids) > 1:
        return {**out, "reason": f"Mentions more than one request ({', '.join(ids)}). A person should split it."}
    rid = ids[0]
    out["request_id"] = rid
    if rid not in by_id:
        return {**out, "reason": f"{rid} doesn't exist in the tracker."}
    req = by_id[rid]
    if req["confidential_backfill"]:
        return {**out, "reason": "Confidential request: not sent to the AI. Forwarded to the restricted "
                                 "HR/Finance list for a person to handle."}

    sender = mail["from"].strip().lower()
    role = APPROVER_ADDRESSES.get(sender) or ("Requester" if sender == requester_address(req) else None)

    ai = intent(mail["subject"], mail["body"])
    if ai is None:
        return {**out, "reason": "AI check unavailable, so a person sorts it (safe default)."}
    out.update(intent=ai["intent"], confidence=ai["confidence"], source="ai")
    if ai["confidence"] < MIN_CONFIDENCE or ai["intent"] == "other":
        return {**out, "reason": f"Unclear what the sender wants ({ai.get('reason', '')}). A person sorts it."}

    s = status(req, today)
    if ai["intent"] == "status":
        if role is None:
            return {**out, "reason": "Status question from someone outside this request. A person replies."}
        where = (f"is {s['stage'].lower()}" if s["owner"] is None else
                 f"is waiting on {s['owner']} ({s['hours_waiting'] // 24} days so far)")
        return {**out, "decision": "auto_reply", "reason": "Status question from someone on this request.",
                "reply": f"{rid} ({_role(req)}) {where}. You'll be told as soon as it moves."}
    if s["owner"] is None:
        return {**out, "reason": f"{rid} is already {s['stage'].lower()}. A person checks the reply."}
    if ai["intent"] == "answer":
        if role != "Requester" or s["owner"] != "Requester":
            return {**out, "reason": "Looks like an answer, but there's no open question from this sender."}
        return {**out, "decision": "suggest", "action": ("reply", mail["body"]),
                "reason": f"The requester answered {open_question(req)['step']}'s question."}
    # approve / reject / question: only the approver of the current step may do these.
    if s["owner"] == "Requester":
        return {**out, "reason": f"{rid} is waiting for the requester's answer, so it can't be decided yet."}
    if role != s["owner"]:
        who = "the requester" if role == "Requester" else (role or "someone outside the approval chain")
        return {**out, "reason": f"Sent by {who}, but only the {s['owner']} approver can "
                                 f"{ai['intent']} at this step. A person checks it."}
    action = {"approve": ("approve", None), "reject": ("reject", mail["body"]),
              "question": ("info", mail["body"])}[ai["intent"]]
    what = {"approve": f"Approve {rid}", "reject": f"Reject {rid}",
            "question": f"Send the question to {rid}'s requester (Need more info)"}[ai["intent"]]
    return {**out, "decision": "suggest", "action": action,
            "reason": f"{what} at the {s['owner']} step. Waiting for the approver to confirm."}



# ---- Step 10: department leaders hear about requests up front ----
# "Some leaders find out about requests after the fact." The form only asks whether a request was
# pre-approved; nothing tells the leader of the department being hired into. Here every department
# on the form hears about it when it's submitted. Who leads each department isn't in the export;
# in practice it comes from the HR system (the org chart).

PREAPPROVAL = {"elt_member": "It was submitted by an ELT member.",
               "preapproved_verbal": "It was pre-approved verbally only, with no written record.",
               "no": "It is NOT pre-approved.",
               None: "The pre-approval question was left blank."}


def leader_alerts(req):
    """A heads-up to the leader of each department on the form, sent when the request is submitted.
    One message @mentions every department leader on the form. Asks them to confirm unless an ELT
    member submitted it. Confidential requests are skipped: the restricted HR/Finance list handles them."""
    if req["confidential_backfill"]:
        return []
    depts = req["departments_on_form"]
    pre = req["elt_member_or_preapproved"]
    where = "your department" if len(depts) == 1 else f"your departments ({' and '.join(depts)})"
    msg = (f"Heads-up: {req['request_id']} ({req['role_title']}, {req['request_type'].replace('_', ' ')}) "
           f"was submitted for {where} by the {req['requester']['team']} team. "
           f"{PREAPPROVAL.get(pre, PREAPPROVAL[None])}")
    if pre != "elt_member":
        msg += (" Please confirm you support it before HR and Finance decide, or reply with concerns."
                if len(depts) == 1 else
                " Each leader, please confirm you support it before HR and Finance decide, or reply with concerns.")
    return [{"request_id": req["request_id"], "sent_at": date.fromisoformat(req["submitted_at"]),
             "recipient": "Leaders", "to": " @".join(f"{d} leader" for d in depts), "message": msg}]
