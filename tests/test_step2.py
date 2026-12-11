"""Step 2: Automatic 48-hour Slack nudges. Today is fixed at the export date, 2026-11-04."""
from datetime import date

import logic

TODAY = logic.EXPORT_DATE
REQS = {r["request_id"]: r for r in logic.load_requests()}


def nudges(req_id, today=TODAY):
    return logic.nudges(REQS[req_id], today)


def recipients(req_id):
    return [n["recipient"] for n in logic.notifications(REQS[req_id])]


def test_req108_under_48_hours_no_nudge():
    assert nudges("REQ-108") == []


def test_req107_exactly_48_hours_one_nudge():
    assert len(nudges("REQ-107")) == 1


def test_long_waits_nudge_every_48_hours():
    assert len(nudges("REQ-102")) == 11
    assert len(nudges("REQ-103")) == 9


def test_confidential_nudges_go_to_restricted_list_only():
    assert {n["recipient"] for n in nudges("REQ-103")} == {logic.RESTRICTED}


def test_confidential_nudges_hide_role_title():
    assert all("Data Analyst" not in n["message"] for n in nudges("REQ-103"))


def test_decided_requests_get_no_nudges():
    for req_id in ("REQ-101", "REQ-104", "REQ-105"):
        assert nudges(req_id) == []


def test_missed_notifications_are_sent():
    assert recipients("REQ-104") == ["Requester"]
    assert recipients("REQ-105") == ["FP&A"]
    assert recipients("REQ-101") == []


def test_moving_today_back_removes_nudge():
    assert nudges("REQ-107", date(2026, 11, 3)) == []


def test_template_message_text():
    third = nudges("REQ-102")[2]
    assert third["message"] == "Reminder #3: REQ-102 (Senior Backend Engineer) has waited 6 days for HR review."
