"""Step 9: the email gatekeeper (outgoing), daily digest, and inbox sorter (incoming)."""
from datetime import date
from types import SimpleNamespace

import logic

REQS = logic.load_requests()
BY_ID = {r["request_id"]: r for r in REQS}
TODAY = logic.EXPORT_DATE


def ai(decision, confidence=0.9, reason="test"):
    return lambda payload: {"decision": decision, "confidence": confidence, "reason": reason}


def gate(requests=REQS, urgency=lambda p: None, today=TODAY):
    return {d["request_id"]: d for d in logic.gatekeep(requests, REQS, today, urgency)}


def replaced(rid, new):
    return [new if r["request_id"] == rid else r for r in REQS]


# ---- Gatekeeper rules ----

def test_escalations_always_send_now_even_if_ai_says_digest():
    d = gate(urgency=ai("digest"))["REQ-102"]
    assert d["decision"] == "send_now" and d["source"] == "rules" and d["to"] == "Head of People"


def test_confidential_never_goes_to_the_ai():
    seen = []
    gate(urgency=lambda p: seen.append(p) or None)
    assert all(p["request_id"] != "REQ-103" for p in seen)
    assert gate()["REQ-103"]["payload"] is None


def test_incomplete_form_is_held_for_a_person():
    d = gate()["REQ-107"]
    assert d["decision"] == "hold" and "missing" in d["reason"]


def test_ai_decides_digest_when_confident():
    d = gate(urgency=ai("digest"))["REQ-106"]
    assert d["decision"] == "digest" and d["source"] == "ai"


def test_ai_unsure_means_send_now():
    d = gate(urgency=ai("digest", confidence=0.5))["REQ-106"]
    assert d["decision"] == "send_now" and d["source"] == "fallback"


def test_ai_unavailable_means_send_now():
    d = gate(urgency=lambda p: None)["REQ-106"]
    assert d["decision"] == "send_now" and d["source"] == "fallback"


def test_ai_sees_only_safe_fields():
    seen = []
    gate(urgency=lambda p: seen.append(p) or None)
    allowed = {"request_id", "request_type", "stage", "days_waiting", "reminders_ignored",
               "days_until_target_start"}
    assert seen and all(set(p) == allowed for p in seen)


def test_not_due_requests_get_no_email():
    assert "REQ-108" not in gate()          # 24h waiting: no overdue reminder


def test_approved_request_email_is_dropped():
    r = logic.apply_action(BY_ID["REQ-106"], "approve", TODAY)
    d = gate(replaced("REQ-106", r))["REQ-106"]
    assert d["decision"] == "drop" and "Already approved" in d["reason"]


def test_paused_request_email_is_dropped():
    r = logic.apply_action(BY_ID["REQ-106"], "info", TODAY, "Is this budgeted?")
    d = gate(replaced("REQ-106", r))["REQ-106"]
    assert d["decision"] == "drop" and "Paused" in d["reason"]


def test_moved_on_request_email_is_dropped():
    r = logic.apply_action(BY_ID["REQ-102"], "approve", TODAY)       # HR done, Finance clock just started
    d = gate(replaced("REQ-102", r))["REQ-102"]
    assert d["decision"] == "drop" and "Finance step" in d["reason"]


# ---- Daily digest ----

def test_digest_groups_items_and_lists_other_open_requests():
    later = date(2026, 11, 6)        # REQ-108 (HR) is overdue too by now
    decisions = logic.gatekeep(REQS, REQS, later, ai("digest"))
    digests = logic.digests(decisions, REQS, later)
    hr = [d for d in digests if d["to"] == "HR"]
    assert hr and "REQ-108" in hr[0]["body"]
    assert hr[0]["subject"].startswith("Daily digest:")


def test_no_digest_when_nothing_is_digested():
    assert logic.digests(logic.gatekeep(REQS, REQS, TODAY), REQS, TODAY) == []


# ---- Inbox sorter ----

def mail(frm, subject, body, mid="t1"):
    return {"id": mid, "from": frm, "subject": subject, "body": body, "received": TODAY}


def intent(name, confidence=0.95):
    return lambda subject, body: {"intent": name, "confidence": confidence, "reason": "test"}


def test_approver_approval_becomes_a_suggestion_not_an_action():
    t = logic.triage(mail("finance.approver@company.com", "Re: REQ-106", "Approved."),
                     REQS, TODAY, intent("approve"))
    assert t["decision"] == "suggest" and t["action"] == ("approve", None)
    assert logic.status(BY_ID["REQ-106"], TODAY)["stage"] == "Finance"      # nothing changed yet


def test_wrong_sender_cannot_approve():
    t = logic.triage(mail("dev.rao@company.com", "REQ-108", "Approved!"), REQS, TODAY, intent("approve"))
    assert t["decision"] == "person" and "only the HR approver" in t["reason"]


def test_question_becomes_need_more_info():
    t = logic.triage(mail("hr.approver@company.com", "Re: REQ-107", "Is this pre-approved?"),
                     REQS, TODAY, intent("question"))
    assert t["action"] == ("info", "Is this pre-approved?")


def test_requester_status_question_gets_auto_reply():
    t = logic.triage(mail("ravi.menon@company.com", "Any update on REQ-102?", "Where is it?"),
                     REQS, TODAY, intent("status"))
    assert t["decision"] == "auto_reply" and "waiting on HR" in t["reply"]


def test_confidential_mail_is_not_sent_to_ai():
    seen = []
    t = logic.triage(mail("finance.approver@company.com", "REQ-103", "Let's talk."), REQS, TODAY,
                     lambda s, b: seen.append(b) or {"intent": "approve", "confidence": 1})
    assert t["decision"] == "person" and not seen


def test_no_request_id_goes_to_a_person():
    t = logic.triage(mail("events@company.com", "Lunch", "Pizza"), REQS, TODAY, intent("approve"))
    assert t["decision"] == "person" and "No request ID" in t["reason"]


def test_unsure_ai_goes_to_a_person():
    t = logic.triage(mail("finance.approver@company.com", "REQ-106", "hmm"), REQS, TODAY,
                     intent("approve", confidence=0.4))
    assert t["decision"] == "person"


def test_ai_unavailable_goes_to_a_person():
    t = logic.triage(mail("finance.approver@company.com", "REQ-106", "ok"), REQS, TODAY)
    assert t["decision"] == "person" and "unavailable" in t["reason"]


def test_requester_answer_is_suggested_as_reply():
    r = logic.apply_action(BY_ID["REQ-106"], "info", TODAY, "Budgeted?")
    t = logic.triage(mail("tomas.varga@company.com", "Re: REQ-106", "Yes, Q1 budget."),
                     replaced("REQ-106", r), TODAY, intent("answer"))
    assert t["decision"] == "suggest" and t["action"] == ("reply", "Yes, Q1 budget.")


def test_sample_inbox_sorts_as_expected_with_a_sensible_ai():
    guesses = {"m1": "approve", "m2": "question", "m3": "status", "m4": "approve", "m5": "other", "m6": "other"}
    mails = logic.sample_inbox(TODAY)
    out = {m["id"]: logic.triage(m, REQS, TODAY, intent(guesses[m["id"]])) for m in mails}
    assert [out[k]["decision"] for k in sorted(out)] == [
        "suggest", "suggest", "auto_reply", "person", "person", "person"]


# ---- Model answers are checked ----

class FakeClient:
    def __init__(self, text, stop="end_turn"):
        self.messages = SimpleNamespace(create=lambda **kw: SimpleNamespace(
            stop_reason=stop, content=[SimpleNamespace(type="text", text=text)]))


def test_model_json_is_parsed_and_checked():
    ok = logic.ai_urgency({}, FakeClient('{"decision": "digest", "reason": "x", "confidence": 0.8}'))
    assert ok["decision"] == "digest" and ok["confidence"] == 0.8
    assert logic.ai_urgency({}, FakeClient('{"decision": "maybe", "confidence": 1}')) is None
    assert logic.ai_urgency({}, FakeClient("not json")) is None
    assert logic.ai_intent("s", "b", FakeClient('{"intent": "approve", "confidence": 1}',
                                                stop="max_tokens")) is None
