"""Step 3: Email alerts when a Slack nudge is ignored. Uses a fake sender; never sends real email."""
from datetime import date

import logic

TODAY = logic.EXPORT_DATE
REQS = {r["request_id"]: r for r in logic.load_requests()}


def emails(req_id, today=TODAY):
    return logic.email_alerts(REQS[req_id], today)


def test_req107_one_nudge_but_no_email_yet():
    assert len(logic.nudges(REQS["REQ-107"], TODAY)) == 1
    assert emails("REQ-107") == []


def test_long_waits_get_emails():
    assert len(emails("REQ-102")) == 10
    assert len(emails("REQ-103")) == 8


def test_req107_first_email_on_nov_6():
    assert len(emails("REQ-107", date(2026, 11, 6))) == 1


def test_confidential_email_is_generic_and_restricted():
    for e in emails("REQ-103"):
        assert "confidential" in e["subject"]
        assert "Data Analyst" not in e["subject"] + e["body"]
        assert e["recipient"] == logic.RESTRICTED


def test_decided_requests_get_no_emails():
    for req_id in ("REQ-101", "REQ-104", "REQ-105"):
        assert emails(req_id) == []


def test_send_email_calls_sender_once():
    calls = []
    logic.send_email("Test subject", "Test body", lambda s, b: calls.append((s, b)))
    assert calls == [("Test subject", "Test body")]
