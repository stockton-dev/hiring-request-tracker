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
