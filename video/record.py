"""Click through the local app scene by scene and record the screen.
Each scene lasts as long as its voice clip. Writes video/raw.webm and video/timeline.json.
Needs the app running at http://localhost:8501. Use --dry for a quick test with short scenes."""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from scenes import SCENES  # noqa: E402

DRY = "--dry" in sys.argv
URL = "http://localhost:8501"
W, H = 1440, 900
PAD = 0.6  # pause after each clip


def clip_seconds(name):
    path = f"video/audio/{name}.mp3"
    if DRY or not os.path.exists(path):
        return 2.0
    err = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", path], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def run(page):
    main = page.locator('[data-testid="stMain"]')

    def settle(ms=1800):
        page.wait_for_timeout(ms)
        # wait while Streamlit is rerunning
        page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
        page.wait_for_timeout(300)
        page.evaluate("document.querySelector('[data-testid=\"stSidebarContent\"]')?.scrollTo(0, 0)")

    def mark(loc, ms=900):
        loc.scroll_into_view_if_needed()
        loc.evaluate("e => { e.style.outline = '3px solid #e01e5a'; e.style.outlineOffset = '3px'; "
                     "e.style.borderRadius = '6px'; setTimeout(() => e.style.outline = '', 2500); }")
        page.wait_for_timeout(ms)

    def click(loc):
        mark(loc, 700)
        loc.click()
        settle()

    def channel(name):
        click(page.locator('[data-testid="stSidebar"] button').filter(has_text=name).first)

    def expander(text):
        e = page.locator('[data-testid="stExpander"]').filter(has_text=text).first
        click(e.locator("summary").first)
        return e

    def tab(name):
        click(page.get_by_role("tab", name=name))

    def typing(loc, text):
        mark(loc, 400)
        loc.click()
        loc.press_sequentially(text, delay=35)
        loc.press("Tab")
        settle(800)

    def top():
        page.mouse.wheel(0, -5000)
        page.wait_for_timeout(400)

    actions = {
        "intro": lambda: None,
        "leaders": lambda: (channel("#dept-leaders"),
                            mark(main.get_by_text("Heads-up: REQ-104").first, 1200),
                            mark(main.get_by_text("NOT pre-approved").first, 1200)),
        "escalated": lambda: (channel("#hr-approvals"),
                              mark(main.get_by_text("⬆️ escalated").first, 1200),
                              mark(main.get_by_text("What the model saw").first, 600)),
        "review": lambda: expander("Review REQ-102"),
        "approve_hr": lambda: click(page.locator('[data-testid="stExpander"]').filter(has_text="Review REQ-102")
                                    .get_by_role("button", name=re.compile("Approve")).first),
        "need_info": lambda: (channel("#finance-approvals"),
                              _need_info()),
        "answer": lambda: (channel("Requester DMs"), _answer()),
        "approve_fin": lambda: (channel("#finance-approvals"),
                                click(expander("Review REQ-106")
                                      .get_by_role("button", name=re.compile("Approve")).first)),
        "fpa": lambda: channel("#fpa-planning"),
        "time": lambda: (top(), _set_date("2026/11/05")),
        "gatekeeper": lambda: (tab("✉ Email outbox"), mark(main.get_by_text("Today's emails").first, 800),
                               mark(main.get_by_text("Without gatekeeper").first, 800),
                               mark(main.get_by_text("Dropped").first, 800),
                               mark(main.get_by_text("Held for a person").first, 800)),
        "digest": lambda: expander("Daily digest:"),
        "inbox": lambda: (top(), tab("📥 Inbox"), mark(main.get_by_text("Suggested action").first, 900)),
        "confirm": lambda: (mark(main.get_by_text("only the HR approver can").first, 1500),
                            mark(page.get_by_role("button", name="Confirm").first, 1200)),
        "tracker": lambda: (top(), tab("📋 Tracker")),
        "outro": lambda: (tab("💬 Slack"), top()),
    }

    def _need_info():
        e = expander("Review REQ-106")
        typing(e.get_by_role("textbox"), "Is this role in the Q1 budget?")
        click(e.get_by_role("button", name=re.compile("Need more info")))

    def _answer():
        e = expander("question about REQ-106")
        typing(e.get_by_role("textbox"), "Yes, it is in the approved Q1 budget.")
        click(e.get_by_role("button", name="Send answer"))

    def _set_date(d):
        box = page.locator('[data-testid="stSidebar"] input').first
        mark(box, 500)
        box.click()
        box.press("ControlOrMeta+a")
        box.press_sequentially(d, delay=60)
        box.press("Enter")
        page.keyboard.press("Escape")
        settle(2500)

    timeline = []
    t0 = time.monotonic()
    for name, _ in SCENES:
        start = time.monotonic() - t0
        dur = clip_seconds(name)
        actions[name]()
        left = start + dur + PAD - (time.monotonic() - t0)
        if left > 0:
            page.wait_for_timeout(int(left * 1000))
        timeline.append({"scene": name, "start": round(start, 3)})
        print(f"{name}: start {start:.1f}s, clip {dur:.1f}s")
    timeline.append({"scene": "end", "start": round(time.monotonic() - t0, 3)})
    return timeline


with sync_playwright() as p:
    browser = p.chromium.launch()
    shutil.rmtree("video/raw", ignore_errors=True)
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                              record_video_dir="video/raw", record_video_size={"width": W, "height": H})
    page = ctx.new_page()
    t_video = time.monotonic()      # the recording starts with the page
    page.goto(URL)
    page.get_by_text("Hiring Request Tracker").first.wait_for(timeout=60000)
    page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=90000)
    page.wait_for_timeout(1500)
    page.keyboard.press("Escape")       # close the welcome tutorial pop-up
    page.wait_for_timeout(800)
    # Everything before the first scene is cut later.
    lead = time.monotonic() - t_video
    timeline = run(page)
    video = page.video.path()
    ctx.close()
    browser.close()

shutil.move(video, "video/raw.webm")
shutil.rmtree("video/raw", ignore_errors=True)
json.dump({"lead": lead, "scenes": timeline}, open("video/timeline.json", "w"), indent=1)
print("saved video/raw.webm and video/timeline.json")
