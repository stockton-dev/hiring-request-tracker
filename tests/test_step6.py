"""Step 6: Approval chain handoffs. When HR completes, Finance is told right away."""
from datetime import date, timedelta
from types import SimpleNamespace

import logic

TODAY = logic.EXPORT_DATE
REQS = {r["request_id"]: r for r in logic.load_requests()}


def handoffs(req_id):
    return logic.handoffs(REQS[req_id])


def test_chain_matches_the_export_routing():
    assert [name for name, _ in logic.CHAIN] == ["HR", "Finance"]


def test_hr_complete_hands_off_to_finance_same_day():
    (h,) = handoffs("REQ-106")
    assert h["recipient"] == "Finance"
    assert h["sent_at"] == date(2026, 10, 28)  # the day HR completed
    assert "completed by HR" in h["message"]


def test_hr_still_pending_means_no_handoff():
    for req_id in ("REQ-102", "REQ-107", "REQ-108"):
        assert handoffs(req_id) == []


def test_every_request_past_hr_gets_one_handoff():
    with_handoff = sorted(r for r in REQS if handoffs(r))
    assert with_handoff == ["REQ-101", "REQ-103", "REQ-104", "REQ-105", "REQ-106"]


def test_confidential_handoff_is_restricted_and_hides_role():
    (h,) = handoffs("REQ-103")
    assert h["recipient"] == logic.RESTRICTED
    assert "Data Analyst" not in h["message"]


def test_finance_nudge_clock_starts_at_handoff():
    (h,) = handoffs("REQ-106")
    first_nudge = logic.nudges(REQS["REQ-106"], TODAY)[0]
    assert first_nudge["sent_at"] == h["sent_at"] + timedelta(hours=48)


def test_old_handoff_not_resent_after_decision():
    # REQ-101 was approved and everyone told: its Oct 9 handoff is history, nothing is due now.
    calls = []
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: calls.append(kw)))
    assert logic.write_message(REQS["REQ-101"], TODAY, client) is None
    assert calls == []


def test_handoff_is_the_latest_message_before_any_nudge():
    # On Oct 29 REQ-106 has been with Finance 24h: no nudge yet, so the handoff is what goes out.
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text="AI handoff.")])))
    out = logic.write_message(REQS["REQ-106"], date(2026, 10, 29), client)
    assert out["recipient"] == "Finance"
    assert out["message"] == "@Finance AI handoff."
    assert out["payload"]["action_needed"] == "Review and approve or reject at the Finance step"
