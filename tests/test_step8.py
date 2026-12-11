"""Step 8: escalation to the manager, "Need more info", and real escalation emails."""
from datetime import date

import pytest

import logic

REQS = {r["request_id"]: r for r in logic.load_requests()}
TODAY = logic.EXPORT_DATE


# ---- Escalation ----

def test_first_three_reminders_go_to_the_owner():
    n = logic.nudges(REQS["REQ-102"], TODAY)
    assert [x["escalated"] for x in n[:3]] == [False, False, False]
    assert all(x["to"] is None for x in n[:3])


def test_fourth_reminder_escalates_to_the_manager():
    n4 = logic.nudges(REQS["REQ-102"], TODAY)[3]
    assert n4["escalated"] and n4["to"] == "Head of People"
    assert n4["recipient"] == "HR"                 # still shows in #hr-approvals
    assert n4["message"].startswith("Escalation: REQ-102")


def test_finance_escalates_to_cfo():
    r = logic.apply_action(REQS["REQ-102"], "approve", TODAY)       # now at Finance
    n = logic.nudges(r, date(2026, 11, 12))                         # 8 days later = reminder #4
    assert n[-1]["escalated"] and n[-1]["to"] == "CFO"


def test_escalation_emails_go_to_the_manager_after_two_owner_emails():
    emails = logic.email_alerts(REQS["REQ-102"], TODAY)
    assert [e["to"] for e in emails[:2]] == ["HR", "HR"]
    assert emails[2]["to"] == "Head of People" and emails[2]["subject"].startswith("Escalation:")


def test_confidential_escalation_hides_the_role():
    e = [e for e in logic.email_alerts(REQS["REQ-103"], TODAY) if e["escalated"]][0]
    assert "confidential" in e["subject"] and "Data Analyst" not in e["subject"] + e["body"]


def test_escalation_mentions_manager_in_slack_message():
    class Fail:
        class messages:
            @staticmethod
            def create(**kw):
                raise RuntimeError("down")
    out = logic.write_message(REQS["REQ-102"], TODAY, Fail())
    assert out["message"].startswith("@Head of People ")


# ---- Need more info ----

def ask(rid="REQ-102", on=TODAY, q="Is this backfilling Sam's role?"):
    return logic.apply_action(REQS[rid], "info", on, q)


def test_need_more_info_sends_it_to_the_requester():
    r = ask()
    s = logic.status(r, TODAY)
    assert (s["stage"], s["owner"], s["hours_waiting"]) == ("Needs info", "Requester", 0)
    m = logic.info_messages(r)[0]
    assert m["recipient"] == "Requester" and "Is this backfilling Sam's role?" in m["message"]


def test_clock_pauses_for_approver_while_waiting_on_requester():
    r = ask()
    later = date(2026, 11, 8)
    assert all(n["recipient"] == "Requester" for n in logic.nudges(r, later))
    assert not any(n["escalated"] for n in logic.nudges(r, later))   # requester is never escalated


def test_reply_restarts_the_approvers_clock():
    r = logic.apply_action(ask(), "reply", date(2026, 11, 5), "No, it's a new role.")
    s = logic.status(r, date(2026, 11, 5))
    assert (s["stage"], s["hours_waiting"]) == ("HR", 0)              # fresh 48h, not 23 days late
    assert logic.nudges(r, date(2026, 11, 5)) == []
    back = logic.info_messages(r)[-1]
    assert back["recipient"] == "HR" and "No, it's a new role." in back["message"]


def test_question_and_answer_show_in_review_details():
    r = logic.apply_action(ask(), "reply", date(2026, 11, 5), "New role.")
    labels = [k for k, _ in logic.review_details(r, date(2026, 11, 5))]
    assert any(k.startswith("Asked by HR") for k in labels)
    assert any(k.startswith("Requester's answer") for k in labels)


def test_question_and_answer_never_sent_to_model():
    r = logic.apply_action(ask(q="SECRET-Q"), "reply", date(2026, 11, 5), "SECRET-A")
    r = logic.apply_action(r, "approve", date(2026, 11, 5))
    payload = str(logic.redact(r, date(2026, 11, 9)))
    assert "SECRET" not in payload


def test_confidential_answer_goes_to_restricted_channel():
    r = logic.apply_action(ask("REQ-103"), "reply", TODAY, "ok")
    assert logic.info_messages(r)[-1]["recipient"] == logic.RESTRICTED


def test_cannot_decide_while_waiting_on_requester():
    with pytest.raises(ValueError):
        logic.apply_action(ask(), "approve", TODAY)


def test_question_is_required():
    with pytest.raises(ValueError):
        logic.apply_action(REQS["REQ-102"], "info", TODAY, "")


# ---- Real email: only to allowed addresses ----

def test_email_only_to_allowed_recipients(monkeypatch):
    monkeypatch.setenv("EMAIL_TO", "me@example.com")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "boss@example.com, cfo@example.com")
    assert logic.allowed_recipients() == ["me@example.com", "boss@example.com", "cfo@example.com"]
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    with pytest.raises(ValueError):            # rejected before any connection is made
        logic.gmail_sender("s", "b", to="stranger@example.com")


def test_visitor_address_must_be_valid(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    for bad in ["", "not-an-email", "a@b", "a@b.com, c@d.com", "x <a@b.com>"]:
        with pytest.raises(ValueError):
            logic.gmail_sender("s", "b", to=bad, visitor=True)
    assert logic.valid_email("marie@company.com")


def test_visitor_email_gets_demo_footer(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, *a): pass
        def send_message(self, msg): sent["to"], sent["body"] = msg["To"], msg.get_content()

    import smtplib
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    monkeypatch.delenv("EMAIL_ALLOWLIST", raising=False)
    logic.gmail_sender("Subject", "Alert text", to="marie@company.com", visitor=True)
    assert sent["to"] == "marie@company.com"
    assert sent["body"].startswith("Alert text") and "test alert from the Hiring Request Tracker demo" in sent["body"]
