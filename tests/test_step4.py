"""Step 4: AI-written messages. Uses a fake client; never calls the real API."""
import json
from types import SimpleNamespace

import logic

TODAY = logic.EXPORT_DATE
REQS = {r["request_id"]: r for r in logic.load_requests()}


class FakeClient:
    """Stands in for anthropic.Anthropic(): records what was sent, returns fixed text."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("API down")
        # Real replies start with a thinking block, so the fake does too.
        return SimpleNamespace(stop_reason="end_turn", content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text="AI wrote this."),
        ])


def sensitive_values(req):
    hr, fin = req["hr_step"], req["finance_step"]
    vals = [req["requester"]["name"], req["justification"], hr["notes"], fin["comments"],
            hr["comp_range_low_usd"], hr["comp_range_high_usd"]]
    return [str(v) for v in vals if v is not None]


def test_redacted_payload_has_only_allowed_keys():
    for req in REQS.values():
        assert set(logic.redact(req, TODAY)) == logic.ALLOWED_FIELDS


def test_no_sensitive_values_reach_the_model():
    for req in REQS.values():
        client = FakeClient()
        logic.write_message(req, TODAY, client)
        sent = json.dumps(client.calls)
        for value in sensitive_values(req):
            assert value not in sent, f"{req['request_id']} leaked {value!r}"


def test_confidential_never_calls_the_model():
    client = FakeClient()
    out = logic.write_message(REQS["REQ-103"], TODAY, client)
    assert client.calls == []
    assert out["source"] == "template"


def test_model_failure_falls_back_to_template():
    out = logic.write_message(REQS["REQ-102"], TODAY, FakeClient(fail=True))
    assert out["source"] == "template"
    # Step 8: reminder #11 is past 3 reminders + 2 emails, so it escalates to the manager.
    assert out["message"].startswith("@Head of People Escalation: REQ-102")


def test_mention_added_after_generation():
    client = FakeClient()
    out = logic.write_message(REQS["REQ-104"], TODAY, client)  # requester notification
    # Step 7: Finance's comment from the export is added by code, after generation.
    assert out["message"] == "@Jonah Pike AI wrote this. Comment: Over budget for Q4. Revisit in Q1."
    sent = json.dumps(client.calls)
    assert "@Jonah" not in sent
    assert "Jonah Pike" not in sent
    assert "Over budget" not in sent


def test_nothing_due_returns_none():
    assert logic.write_message(REQS["REQ-101"], TODAY, FakeClient()) is None
    assert logic.write_message(REQS["REQ-108"], TODAY, FakeClient()) is None
