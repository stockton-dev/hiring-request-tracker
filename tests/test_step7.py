"""Step 7: Approving and rejecting from Slack. Actions return a copy; the JSON is never changed."""
from datetime import date

import pytest

import logic

TODAY = logic.EXPORT_DATE
NOV6 = date(2026, 11, 6)
REQS = {r["request_id"]: r for r in logic.load_requests()}


def act(req_id, action, on=TODAY):
    return logic.apply_action(REQS[req_id], action, on)


def test_hr_approve_sends_to_finance():
    r = act("REQ-102", "approve")
    s = logic.status(r, TODAY)
    assert (s["stage"], s["owner"], s["hours_waiting"]) == ("Finance", "Finance", 0)
    (h,) = logic.handoffs(r)
    assert (h["recipient"], h["sent_at"]) == ("Finance", TODAY)


def test_hr_approve_stops_hr_nudges_and_starts_finance_clock():
    r = act("REQ-102", "approve")
    assert logic.nudges(r, TODAY) == []                     # HR's 11 reminders stop
    (n,) = logic.nudges(r, NOV6)                            # Finance nudged 48h later
    assert n["recipient"] == "Finance"


def test_finance_approve_closes_and_notifies_requester_and_fpa():
    r = act("REQ-106", "approve")
    assert logic.status(r, TODAY)["stage"] == "Approved"
    sent = {n["recipient"]: n for n in logic.notifications(r)}
    assert set(sent) == {"Requester", "FP&A"}
    assert all(n["sent_at"] == TODAY for n in sent.values())


def test_decisions_in_slack_are_not_flagged_as_missed():
    flags = logic.status(act("REQ-106", "approve"), TODAY)["flags"]
    assert "REQUESTER NOT NOTIFIED" not in flags
    assert "FP&A NOT NOTIFIED" not in flags


def test_hr_reject_ends_request_without_handoff():
    r = act("REQ-107", "reject")
    assert logic.status(r, TODAY)["stage"] == "Rejected"
    assert logic.handoffs(r) == []
    (n,) = logic.notifications(r)
    assert n["recipient"] == "Requester" and "rejected by HR" in n["message"]


def test_confidential_reject_hides_role():
    r = act("REQ-103", "reject")
    (n,) = logic.notifications(r)
    assert "Data Analyst" not in n["message"] and "rejected by Finance" in n["message"]


def test_full_chain_hr_then_finance():
    r = logic.apply_action(REQS["REQ-108"], "approve", TODAY)   # HR -> Finance
    r = logic.apply_action(r, "approve", NOV6)                   # Finance -> Approved
    assert logic.status(r, NOV6)["stage"] == "Approved"
    assert {n["recipient"] for n in logic.notifications(r)} == {"Requester", "FP&A"}


def test_original_request_is_not_changed():
    before = repr(REQS["REQ-102"])
    act("REQ-102", "approve")
    assert repr(REQS["REQ-102"]) == before


def test_cannot_act_on_decided_or_unknown():
    with pytest.raises(ValueError):
        act("REQ-101", "approve")      # already approved
    with pytest.raises(ValueError):
        act("REQ-102", "maybe")


def test_every_recipient_has_a_channel():
    assert logic.channel_for("HR") == "#hr-approvals"
    assert logic.channel_for(logic.RESTRICTED) == "#restricted-hr-finance"
    assert logic.channel_for("Requester") == "Requester DMs"


def test_new_request_goes_to_hr_on_submission():
    (m,) = logic.intake(REQS["REQ-108"])
    assert (m["recipient"], m["sent_at"]) == ("HR", date(2026, 11, 3))
    (c,) = logic.intake(REQS["REQ-103"])
    assert c["recipient"] == logic.RESTRICTED and "Data Analyst" not in c["message"]


# ---- Review before deciding ----

def review(req, today=TODAY):
    return dict(logic.review_details(req, today))


def test_hr_review_shows_the_form_but_not_comp():
    v = review(REQS["REQ-102"])
    assert v["Role"] == "Senior Backend Engineer"
    assert v["Justification"].startswith("The analytics roadmap")
    assert "Comp range (from HR)" not in v          # HR adds comp; Finance reviews it


def test_finance_review_adds_hr_comp():
    v = review(REQS["REQ-105"] | {"finance_step": {"status": "pending", "status_since": "2026-10-23", "comments": None}})
    assert v["Comp range (from HR)"] == "$95,000 – $120,000"
    assert v["Bonus target"] == "20%"


def test_review_warns_on_missing_preapproval():
    assert review(REQS["REQ-107"])["ELT / pre-approval"].startswith("⚠️")


def test_confidential_review_is_marked():
    assert "Confidential" in review(REQS["REQ-103"])


def test_reject_comment_reaches_requester_not_model():
    r = logic.apply_action(REQS["REQ-106"], "reject", TODAY, comment="No budget until Q2.")
    (n,) = logic.notifications(r)
    assert n["message"].endswith("Comment: No budget until Q2.")
    assert "No budget" not in str(logic.redact(r, TODAY))
