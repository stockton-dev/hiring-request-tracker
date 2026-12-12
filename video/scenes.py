"""The tutorial's scenes: what the voice says, and what happens on screen while it plays."""

SCENES = [
    ("intro", "This is the Hiring Request Tracker. It moves every hiring request from HR to Finance, "
              "keeps people moving with reminders, and makes sure everyone hears the decision. "
              "It looks and works like Slack, so there's nothing new to learn."),
    ("leaders", "It starts when someone submits a request. The leader of each department on the form gets a "
                "heads-up right away, showing whether it was pre-approved. If it wasn't, they're asked to "
                "confirm. So no leader finds out after the fact."),
    ("escalated", "Each team has its own channel. The number next to it shows how many requests are waiting "
                  "on that team. This request has waited over three weeks. After three ignored reminders and "
                  "two emails, it was escalated to the Head of People. The sparkle means Claude wrote the "
                  "message, using only safe fields. Names, pay and notes never go to the AI."),
    ("review", "Before deciding, the approver clicks Review to see the full request: who asked, the role, "
               "the start date and the reason."),
    ("approve_hr", "HR approves, and the request moves to Finance automatically. No forwarding, no chasing."),
    ("need_info", "Finance sees the request with the pay range HR set. Here Finance isn't ready to decide, "
                  "so they ask a question instead. The question goes straight to the person who asked, and "
                  "Finance's review clock pauses, so nobody is counted as late while waiting."),
    ("answer", "The requester answers right in their messages. The answer goes back to Finance, and "
               "Finance's clock starts again."),
    ("approve_fin", "Finance approves. The requester and the planning team are told right away, so the loop "
                    "is always closed."),
    ("fpa", "The planning team gets the approved role, ready to add to the plan."),
    ("time", "You can move the simulated clock forward to watch time pass. Every two days without an "
             "answer, a reminder goes out. Then an email. Then it goes to the manager."),
    ("gatekeeper", "Before any email goes out, a gatekeeper checks it. Rules decide anything that must be "
                   "exact: already decided, paused, or confidential. The AI only decides whether an email is "
                   "urgent, or can wait for a single daily digest. If it isn't sure, the email simply goes "
                   "out. Escalations can never be held back."),
    ("digest", "Instead of a separate email for every request, each approver gets one short summary a day "
               "for anything that isn't urgent."),
    ("inbox", "Replies coming in are sorted too. Code finds the request and checks who sent it. The AI "
              "only reads what the person is asking for."),
    ("confirm", "A requester can't approve their own request. And nothing is approved until the real "
                "approver clicks Confirm."),
    ("tracker", "And the Tracker shows every request in one place: where it is, who it's waiting on, and "
                "for how long."),
    ("outro", "Rules for what must be exact. AI for judgment. A person for anything unclear. "
              "That's the Hiring Request Tracker."),
]
