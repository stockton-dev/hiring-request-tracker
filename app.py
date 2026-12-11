import html
import os
from datetime import date

import anthropic
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import logic

load_dotenv(".env")
st.set_page_config(page_title="Hiring Request Tracker", layout="wide")

# On Streamlit Cloud, read the Secrets box on every run, so newly saved settings work without a restart.
try:
    for _k, _v in st.secrets.items():
        if isinstance(_v, str):
            os.environ[_k] = _v
except Exception:
    pass  # running locally with no secrets file: .env is used instead

# ---------- Slack look ----------
st.markdown("""
<style>
[data-testid="stSidebar"] { background: #3F0E40; }
[data-testid="stSidebar"] * { color: #f2e8f2 !important; }
[data-testid="stSidebar"] input { color: #1d1c1d !important; }
[data-testid="stSidebar"] button * { color: #3F0E40 !important; font-weight: 700; }
.ws { font-size: 1.15rem; font-weight: 800; padding-bottom: .4rem;
      border-bottom: 1px solid #5c2c5e; margin-bottom: .6rem; }
.chan-head { font-weight: 800; font-size: 1.2rem; color: #1d1c1d; }
.chan-sub { color: #616061; font-size: .85rem; margin-bottom: .6rem; }
.msg { display: flex; gap: 10px; padding: 10px 8px 4px 8px; border-top: 1px solid #eee; }
.avatar { width: 36px; height: 36px; border-radius: 6px; background: #611f69; color: white;
          display: flex; align-items: center; justify-content: center; font-size: 18px; flex-shrink: 0; }
.name { font-weight: 800; color: #1d1c1d; }
.app { background: #e8e8e8; color: #616061; font-size: 10px; font-weight: 700;
       padding: 1px 4px; border-radius: 3px; margin-left: 4px; }
.time { color: #616061; font-size: 12px; margin-left: 6px; }
.text { color: #1d1c1d; margin-top: 2px; }
.mention { background: #e8f5fa; color: #1264a3; padding: 0 2px; border-radius: 3px; }
.meta { color: #616061; font-size: 12px; margin-top: 4px; }
.how { font-size: 12.5px; line-height: 1.4; margin-top: 1.2rem; padding-top: .8rem;
       border-top: 1px solid #5c2c5e; }
.how ol { padding-left: 1.1rem; margin: .4rem 0 0 0; }
.how li { margin-bottom: .3rem; }
.done { color: #007a5a; font-weight: 700; font-size: 13px; margin-top: 4px; }
</style>
""", unsafe_allow_html=True)


# ---------- State: approvals clicked in this demo (the JSON file is never changed) ----------
if "actions" not in st.session_state:
    st.session_state.actions = {}          # request_id -> [(action, iso date, comment), ...]

BASE = {r["request_id"]: r for r in logic.load_requests()}


def current(req_id, today):
    """The request after any approvals clicked on or before Today."""
    req = BASE[req_id]
    for action, d, comment in st.session_state.actions.get(req_id, []):
        if date.fromisoformat(d) <= today:
            req = logic.apply_action(req, action, date.fromisoformat(d), comment)
    return req


@st.cache_resource
def get_client():
    return anthropic.Anthropic()


# Fingerprint of the rules: when logic.py changes, saved AI messages are rewritten.
with open(logic.__file__, "rb") as _f:
    import hashlib
    RULES_VERSION = hashlib.sha256(_f.read()).hexdigest()[:12]


@st.cache_data(show_spinner="Claude is writing the latest messages...")
def ai_message(req_id, today, acts, rules_version=RULES_VERSION):
    """Cached per request, date, clicked actions and rules version, so Claude is only called when something changes."""
    req = BASE[req_id]
    for action, d, comment in acts:
        if date.fromisoformat(d) <= today:
            req = logic.apply_action(req, action, date.fromisoformat(d), comment)
    return logic.write_message(req, today, get_client())


# ---------- Sidebar: workspace + channels ----------
with st.sidebar:
    st.markdown('<div class="ws">Impiricus</div>', unsafe_allow_html=True)
    today = st.date_input("Today (simulated clock)", logic.EXPORT_DATE)

requests = [current(rid, today) for rid in BASE]


def needs_action_in(channel):
    n = 0
    for r in requests:
        s = logic.status(r, today)
        if s["owner"]:
            n += logic.channel_for(logic.route(r, s["owner"])) == channel
    return n


channels = list(logic.CHANNELS.values())
with st.sidebar:
    channel = st.radio(
        "Channels", channels,
        format_func=lambda c: f"{c}  ({needs_action_in(c)})" if needs_action_in(c) else c,
    )
    st.caption("(n) = requests waiting for a decision in that channel.")
    if st.button("↺ Reset demo"):
        st.session_state.actions = {}
        st.rerun()

    st.markdown("""
<div class="how">
<b>How it works</b>
<ol>
<li>Pick a team channel above. The number shows how many requests are waiting for that team.</li>
<li>Click <b>Review</b> on a request to see the details.</li>
<li><b>Approve</b>, <b>Reject</b> or <b>Need more info</b>. You can add a short note for the person who asked.</li>
<li>Approved by HR? It goes to Finance automatically.</li>
<li>Approved by Finance? The person who asked and the planning team hear about it right away.</li>
<li>Need more info? The question goes to the person who asked (see <b>Requester DMs</b>). The clock pauses until they answer, then the answer goes back to the approver.</li>
<li>No answer in 2 days? A reminder goes out, then an email. Still nothing after 2 emails? It goes to their manager (marked ⬆️ escalated).</li>
<li>Change <b>Today</b> at the top to move time forward and watch reminders and escalations build up.</li>
<li>Want to see a real email? Open <b>Email outbox</b>, type your email and click <b>Send email</b>.</li>
<li><b>Reset demo</b> starts over. The original data is never changed.</li>
</ol>
</div>
""", unsafe_allow_html=True)

# ---------- Header + counts ----------
st.title("Hiring Request Tracker")
s = logic.summary(requests, today)
cols = st.columns(8)
cols[0].metric("Requests", s["total"])
cols[1].metric("Waiting on HR", s["waiting_on_hr"])
cols[2].metric("Waiting on Finance", s["waiting_on_finance"])
cols[3].metric("Decided", s["decided"])
cols[4].metric("Slack nudges", s["nudges_sent"])
cols[5].metric("Email alerts", s["emails_sent"])
cols[6].metric("Escalations", s["escalations"])
cols[7].metric("Decision notices", s["missed_notifications"])

# Latest message per request, written by Claude (or the template for confidential/failures)
ai = {}
for r in requests:
    acts = tuple(tuple(a) for a in st.session_state.actions.get(r["request_id"], []))
    w = ai_message(r["request_id"], today, acts)
    if w:
        ai[(w["request_id"], w["sent_at"], w["recipient"])] = w

slack_tab, tracker_tab, email_tab = st.tabs(["💬 Slack", "📋 Tracker", "✉ Email outbox"])

# ---------- Slack ----------
with slack_tab:
    st.markdown(f'<div class="chan-head">{html.escape(channel)}</div>'
                f'<div class="chan-sub">Messages from the Hiring Tracker app · '
                f'{needs_action_in(channel)} waiting for a decision here</div>', unsafe_allow_html=True)

    cards = []
    for r in requests:
        msgs = [m for m in logic.intake(r) + logic.handoffs(r) + logic.info_messages(r) + logic.nudges(r, today) + logic.notifications(r)
                if m["sent_at"] <= today and logic.channel_for(m["recipient"]) == channel]
        if msgs:
            latest = sorted(msgs, key=lambda m: m["sent_at"])[-1]
            cards.append((latest, len(msgs) - 1, r))
    cards.sort(key=lambda c: c[0]["sent_at"])        # oldest at top, like Slack

    def waiting_here(r):
        o = logic.status(r, today)["owner"]
        return o and logic.channel_for(logic.route(r, o)) == channel

    # Approval channels: requests that moved on are history. FP&A / requester messages always matter.
    approval_channel = channel in ("#hr-approvals", "#finance-approvals", "#restricted-hr-finance", "Requester DMs")
    history = [c for c in cards if approval_channel and not waiting_here(c[2])]
    cards = [c for c in cards if c not in history]

    if not cards:
        st.info("Nothing waiting in this channel. Try another channel or move Today forward.")

    def render(m, earlier, r):
        rid = r["request_id"]
        w = ai.get((rid, m["sent_at"], m["recipient"]))
        mention = logic._mention(r, m.get("to") or m["recipient"])
        text = w["message"] if w else f"{mention} {m['message']}"
        body = text[len(mention):] if text.startswith(mention) else " " + text
        sparkle = " ✨" if w and w["source"] == "ai" else ""
        if m.get("escalated"):
            sparkle += " · ⬆️ escalated"
        meta = f'<div class="meta">🔁 {earlier} earlier message(s) about {rid}</div>' if earlier else ""
        st.markdown(
            f'<div class="msg"><div class="avatar">🤖</div><div>'
            f'<span class="name">Hiring Tracker</span><span class="app">APP</span>'
            f'<span class="time">{m["sent_at"]:%b %d}{sparkle}</span>'
            f'<div class="text"><span class="mention">{html.escape(mention)}</span>{html.escape(body)}</div>'
            f'{meta}</div></div>', unsafe_allow_html=True)

        stt = logic.status(r, today)
        owner_channel = None
        if stt["owner"]:
            owner_channel = logic.channel_for(logic.route(r, stt["owner"]))
        if owner_channel == channel and stt["owner"] == "Requester":
            q = logic.open_question(r)
            with st.expander(f"✍️ Answer {q['step']}'s question about {rid}"):
                st.markdown(f"**Question:** {html.escape(q['question'])}")
                answer = st.text_input("Your answer", key=f"a_{rid}")
                if st.button("Send answer", key=f"rp_{rid}", type="primary"):
                    if not answer:
                        st.warning("Type your answer first.")
                    else:
                        st.session_state.actions.setdefault(rid, []).append(
                            ("reply", today.isoformat(), answer))
                        st.toast(f"Answer sent to {q['step']} → their 48-hour clock restarts")
                        st.rerun()
        elif owner_channel == channel:
            nxt = "send to Finance" if stt["owner"] == "HR" else "final approval"
            # Approvers review the full request first; the decision buttons live inside the review.
            with st.expander(f"📄 Review {rid} before deciding ({stt['owner']} step)"):
                st.markdown("\n".join(f"- **{k}:** {html.escape(str(v))}"
                                      for k, v in logic.review_details(r, today)))
                comment = st.text_input("Comment for the requester (optional for a decision, "
                                        "required for Need more info)", key=f"c_{rid}")
                b1, b2, b3, _ = st.columns([2, 1, 1.4, 1.6])
                if b1.button(f"✅ Approve ({nxt})", key=f"ap_{rid}", type="primary"):
                    st.session_state.actions.setdefault(rid, []).append(
                        ("approve", today.isoformat(), comment or None))
                    st.toast(f"{rid} approved by {stt['owner']}" +
                             (" → sent to #finance-approvals" if stt["owner"] == "HR" else
                              " → requester and FP&A notified"))
                    st.rerun()
                if b2.button("❌ Reject", key=f"rj_{rid}"):
                    st.session_state.actions.setdefault(rid, []).append(
                        ("reject", today.isoformat(), comment or None))
                    st.toast(f"{rid} rejected by {stt['owner']} → requester notified")
                    st.rerun()
                if b3.button("❓ Need more info", key=f"in_{rid}"):
                    if not comment:
                        st.warning("Type your question in the comment box first.")
                    else:
                        st.session_state.actions.setdefault(rid, []).append(
                            ("info", today.isoformat(), comment))
                        st.toast(f"Question sent to the requester → {stt['owner']} clock paused")
                        st.rerun()
        elif stt["stage"] in ("Approved", "Rejected") and m["recipient"] in ("Requester", "FP&A"):
            st.markdown(f'<div class="done">✔ {rid} {stt["stage"].lower()}</div>', unsafe_allow_html=True)

        if w:
            if w["payload"] is None:
                st.caption("🔒 Confidential: nothing was sent to the model. A fixed template was used.")
            else:
                with st.expander("What the model saw"):
                    st.json(w["payload"])

    for c in cards:
        render(*c)
    if history:
        with st.expander(f"Earlier messages ({len(history)}): requests that already moved on"):
            for c in history:
                render(*c)


# ---------- Tracker ----------
with tracker_tab:
    rows = []
    for r in requests:
        stt = logic.status(r, today)
        rows.append({
            "Request": r["request_id"],
            "Role": r["role_title"],
            "Stage": stt["stage"],
            "Waiting on": stt["owner"] or "—",
            "Hours waiting": stt["hours_waiting"],
            "Flags": ", ".join(stt["flags"]),
            "Type": r["request_type"],
        })
    df = pd.DataFrame(rows).sort_values("Hours waiting", ascending=False, na_position="last")
    df["Hours waiting"] = df["Hours waiting"].astype("Int64")
    st.dataframe(df, hide_index=True, width="stretch")

# ---------- Email ----------
VISITOR_LIMIT, DAILY_LIMIT = 3, 20


@st.cache_resource
def _email_counter():
    return {}


def daily_email_count():
    """Shared by all visitors of the hosted demo; resets each day."""
    return _email_counter().setdefault(date.today().isoformat(), {"count": 0})


with email_tab:
    emails = sorted((e for r in requests for e in logic.email_alerts(r, today)),
                    key=lambda e: e["sent_at"], reverse=True)
    for e in emails:  # the latest email for a request reuses Claude's text
        w = ai.get((e["request_id"], e["sent_at"], e["recipient"]))
        if w and w["source"] == "ai":
            e["body"], e["ai"] = w["message"], True
    st.caption(f"{len(emails)} email alerts sent because a Slack nudge got no response within 48 hours")

    allowed = logic.allowed_recipients()
    ready = bool(os.getenv("GMAIL_ADDRESS") and os.getenv("GMAIL_APP_PASSWORD") and allowed)
    if emails:
        st.markdown("**Send a real email from your Gmail** (one email per click)")
        esc = [e for e in emails if e["escalated"]]
        pick = st.selectbox(
            "Which alert", emails, index=emails.index(esc[0]) if esc else 0,
            format_func=lambda e: f"{'⬆️ ' if e['escalated'] else ''}{e['sent_at']} · {e['subject']}")
        to = st.selectbox(f"Send to (stands in for: {pick['to']})", allowed or ["(none set)"],
                          disabled=not ready)
        own = st.text_input("Or send it to your own email to try it (optional)",
                            placeholder="you@company.com", disabled=not ready)
        sent_here = st.session_state.setdefault("emails_sent_here", 0)
        day = daily_email_count()
        if st.button("Send email", disabled=not ready):
            visitor = bool(own.strip())
            target = own.strip() if visitor else to
            if visitor and not logic.valid_email(target):
                st.error("Please enter a valid email address.")
            elif sent_here >= VISITOR_LIMIT:
                st.error(f"Limit reached: {VISITOR_LIMIT} test emails per visitor.")
            elif day["count"] >= DAILY_LIMIT:
                st.error("The demo's daily email limit is reached. Please try again tomorrow.")
            else:
                try:
                    logic.send_email(pick["subject"], pick["body"],
                                     lambda subj, body: logic.gmail_sender(subj, body, to=target,
                                                                           visitor=visitor))
                    st.session_state.emails_sent_here += 1
                    day["count"] += 1
                    st.success(f"Sent \"{pick['subject']}\" to {target}")
                except Exception as err:
                    st.error(f"Email failed: {err}")
        st.caption(f"Test emails are limited to {VISITOR_LIMIT} per visitor and {DAILY_LIMIT} per day. "
                   "The text is always the tracker alert above.")
        if not ready:
            missing = [k for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "EMAIL_TO") if not os.getenv(k)]
            st.caption(f"To enable, add to .env or the Streamlit secrets: {', '.join(missing)} "
                       "(plus EMAIL_ALLOWLIST for other addresses). Names only are shown here, never values.")

    with st.container(height=500):
        for e in emails:
            st.markdown(f"**{'⬆️ ' if e['escalated'] else ''}✉ To: {e['to']}** · {e['sent_at']}  \n**{e['subject']}**  \n"
                        f"{'✨ ' if e.get('ai') else ''}{e['body']}")
