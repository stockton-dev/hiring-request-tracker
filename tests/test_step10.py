"""Step 10: department leaders hear about requests when they're submitted, not after the fact."""
from datetime import date

import logic

REQS = {r["request_id"]: r for r in logic.load_requests()}


def alert(rid):
    out = logic.leader_alerts(REQS[rid])
    return out[0] if out else None


def test_leader_is_told_on_the_day_it_is_submitted():
    a = alert("REQ-102")
    assert a["sent_at"] == date(2026, 10, 13) == date.fromisoformat(REQS["REQ-102"]["submitted_at"])
    assert a["to"] == "Engineering leader" and logic.channel_for(a["recipient"]) == "#dept-leaders"


def test_request_from_another_team_tells_the_receiving_leader():
    a = alert("REQ-104")       # Shared Services asking for a Customer Success role
    assert a["to"] == "Customer Success leader" and "by the Shared Services team" in a["message"]


def test_multi_department_request_mentions_every_leader():
    a = alert("REQ-108")
    assert logic._mention(REQS["REQ-108"], a["to"]) == "@Commercial leader @Customer Success leader"
    assert "Each leader, please confirm" in a["message"]


def test_not_preapproved_asks_for_confirmation():
    for rid in ("REQ-102", "REQ-104", "REQ-106", "REQ-108"):
        assert "NOT pre-approved" in alert(rid)["message"] and "confirm" in alert(rid)["message"]


def test_verbal_and_blank_preapproval_also_ask_for_confirmation():
    assert "verbally only" in alert("REQ-101")["message"] and "confirm" in alert("REQ-101")["message"]
    assert "left blank" in alert("REQ-107")["message"] and "confirm" in alert("REQ-107")["message"]


def test_elt_member_request_is_fyi_only():
    a = alert("REQ-105")
    assert "ELT member" in a["message"] and "confirm" not in a["message"]


def test_confidential_backfill_is_not_sent_to_leaders():
    assert alert("REQ-103") is None


def test_every_non_confidential_request_reaches_a_leader():
    told = {r for r in REQS if alert(r)}
    assert told == set(REQS) - {"REQ-103"}
