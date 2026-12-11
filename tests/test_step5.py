"""Step 5: Demo polish. Summary counts with Today fixed at the export date, 2026-11-04."""
from datetime import date

import logic

REQS = logic.load_requests()


def test_summary_counts_on_export_date():
    assert logic.summary(REQS, logic.EXPORT_DATE) == {
        "total": 8,
        "waiting_on_hr": 3,
        "waiting_on_finance": 2,
        "decided": 3,
        "nudges_sent": 24,
        "emails_sent": 20,
        "missed_notifications": 2,
        # Step 8: reminders past 3 (+2 emails) go to the manager: REQ-102 has 8, REQ-103 has 6.
        "escalations": 14,
        "waiting_on_requester": 0,
    }


def test_summary_moves_with_today():
    # Two days later: all 5 pending requests get one more nudge (REQ-108 its first).
    # Emails: REQ-102/103/106/107 get one more (REQ-107 its first); REQ-108 is only at 72h, so none yet.
    s = logic.summary(REQS, date(2026, 11, 6))
    assert s["nudges_sent"] == 24 + 5
    assert s["emails_sent"] == 20 + 4
