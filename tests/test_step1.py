"""Step 1: Tracker. Today is fixed at the export date, 2026-11-04."""
import logic

TODAY = logic.EXPORT_DATE
REQS = {r["request_id"]: r for r in logic.load_requests()}


def s(req_id):
    return logic.status(REQS[req_id], TODAY)


def test_req102_stuck_with_hr():
    assert s("REQ-102")["stage"] == "HR"
    assert s("REQ-102")["owner"] == "HR"
    assert s("REQ-102")["hours_waiting"] == 528


def test_req103_finance_and_confidential():
    assert s("REQ-103")["stage"] == "Finance"
    assert s("REQ-103")["hours_waiting"] == 432
    assert "CONFIDENTIAL" in s("REQ-103")["flags"]


def test_req104_rejected_requester_not_told():
    assert s("REQ-104")["stage"] == "Rejected"
    assert "REQUESTER NOT NOTIFIED" in s("REQ-104")["flags"]


def test_req105_approved_fpa_not_told():
    assert s("REQ-105")["stage"] == "Approved"
    assert "FP&A NOT NOTIFIED" in s("REQ-105")["flags"]
    assert "REQUESTER NOT NOTIFIED" not in s("REQ-105")["flags"]


def test_req107_missing_field():
    assert "MISSING FIELD" in s("REQ-107")["flags"]


def test_req108_multi_dept():
    assert "MULTI-DEPT" in s("REQ-108")["flags"]


def test_req101_clean():
    assert s("REQ-101")["flags"] == []
