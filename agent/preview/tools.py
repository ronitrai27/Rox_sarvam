"""Fake tools for the personal assistant. Nothing here leaves this process: no email, message or meeting is real.

Each tool waits 10-45 s like a slow real service, reports progress while it waits, then returns small demo data.
Actions are remembered for the session: draft an email and it can be sent, book a meeting and it shows up in the calendar.
Anything other people would see asks for approval first (CLAUDE.md rule 4) through a LangGraph interrupt.
"""

from __future__ import annotations

import asyncio
import json
import random
from datetime import datetime, timedelta
from typing import Any, Literal

from langchain.tools import ToolRuntime, tool
from langgraph.types import interrupt

# Seconds per call (shortest, longest) and what the tool is "doing" meanwhile. Step 2 turns these lines into spoken fillers.
WAIT: dict[str, tuple[int, int, list[str]]] = {
    "check_email": (10, 20, ["Opening the inbox", "Reading the latest emails"]),
    "draft_email": (10, 18, ["Writing the draft", "Checking the tone"]),
    "send_email": (10, 15, ["Connecting to Gmail", "Sending"]),
    "search_web": (20, 45, ["Searching the web", "Opening the best pages", "Comparing what they say"]),
    "github_tool": (15, 35, ["Connecting to GitHub", "Reading the repository", "Adding up the numbers"]),
    "slack_tool": (10, 25, ["Opening Slack", "Going through the messages"]),
    "meet_tool": (10, 25, ["Opening the calendar", "Checking the times"]),
    "workspace_tool": (12, 30, ["Searching Notion", "Reading the pages"]),
}


class World:
    """The demo company's data. One per conversation."""

    def __init__(self, wait: float = 1.0, now: datetime | None = None) -> None:
        self.wait = wait                                                # 1 = real waiting, 0 = no waiting (tests)
        self.now = now or datetime.now()
        self.done: dict[str, str] = {}                                  # tool call id -> result, so a retry never acts twice
        self.count = 100
        at = self._at
        self.emails = [
            {"id": "em1", "from": "Priya Nair <priya@brightsmile.example>", "subject": "Pricing for 12 clinics", "received": at(0, 9, 10), "unread": True,
             "body": "Loved the demo. Can you send pricing for all 12 clinics before Friday? We also want WhatsApp reminders."},
            {"id": "em2", "from": "Karan Mehta <karan@northpeak.example>", "subject": "Investor update", "received": at(0, 8, 25), "unread": True,
             "body": "Please share this month's numbers: revenue, burn and active customers. A short call this week also works."},
            {"id": "em3", "from": "GitHub <noreply@github.example>", "subject": "Build failed on main", "received": at(-1, 22, 40), "unread": True,
             "body": "The test job failed on main after pull request 48. 2 of 214 tests failed in the billing module."},
            {"id": "em4", "from": "Simran Kaur <simran@acme.example>", "subject": "Design review moved?", "received": at(-1, 17, 5), "unread": False,
             "body": "Can we move the design review to the afternoon? I have a clash in the morning."},
        ]
        self.drafts: dict[str, dict[str, Any]] = {}
        self.sent: list[dict[str, Any]] = []
        self.meetings = [
            {"id": "mt1", "title": "Team standup", "start": at(0, 10, 0), "minutes": 15, "attendees": ["Simran Kaur", "Dev Patel"]},
            {"id": "mt2", "title": "Design review", "start": at(1, 11, 0), "minutes": 45, "attendees": ["Simran Kaur"]},
            {"id": "mt3", "title": "Call with BrightSmile", "start": at(2, 15, 0), "minutes": 30, "attendees": ["Priya Nair"]},
        ]
        self.slack: dict[str, list[dict[str, str]]] = {
            "general": [{"from": "Dev Patel", "text": "Release 1.4 is live. Watching the error rate."},
                        {"from": "Simran Kaur", "text": "New onboarding screens are ready for review."}],
            "engineering": [{"from": "Dev Patel", "text": "Billing tests are failing after pull request 48. Looking into it, fix by evening."},
                            {"from": "Aman Gill", "text": "Pull request 51 needs a review, it blocks the reminders feature."}],
            "sales": [{"from": "Neha Shah", "text": "BrightSmile wants 12 clinics. Biggest deal this quarter, please send pricing soon."}],
        }
        self.issues = [{"number": 45, "title": "Reminders sent twice for some patients", "label": "bug", "by": "Neha Shah"},
                       {"number": 47, "title": "Add WhatsApp reminders", "label": "feature", "by": "Simran Kaur"}]
        self.pages = [
            {"id": "pg1", "title": "Pricing 2027", "text": "Starter 4,000 rupees per clinic per month. Growth 7,500 with WhatsApp reminders. 15 percent off for 10 or more clinics."},
            {"id": "pg2", "title": "Monthly numbers", "text": "Revenue 6.2 lakh rupees, up 18 percent. Burn 9.5 lakh. 41 active clinics, 3 left this month."},
            {"id": "pg3", "title": "Q1 roadmap", "text": "January: WhatsApp reminders. February: patient app. March: insurance claims."},
        ]

    def _at(self, days: int, hour: int, minute: int) -> str:
        return (self.now + timedelta(days=days)).replace(hour=hour, minute=minute).strftime("%Y-%m-%d %H:%M")

    def new_id(self, prefix: str) -> str:
        self.count += 1
        return f"{prefix}{self.count}"

    async def work(self, runtime: ToolRuntime) -> None:
        """Take as long as a real service would, and say what is happening."""
        name = next(c["name"] for m in reversed(runtime.state["messages"]) for c in getattr(m, "tool_calls", None) or []
                    if c["id"] == runtime.tool_call_id)
        low, high, steps = WAIT[name]
        seconds = random.uniform(low, high)
        for step in steps:
            runtime.stream_writer({"type": "progress", "tool": name, "id": runtime.tool_call_id, "text": step})
            await asyncio.sleep(seconds / len(steps) * self.wait)


def approved(action: str, details: dict[str, Any]) -> str | None:
    """Pause until the user decides. Returns None for yes, or what to tell the model. Runs again on resume, so nothing may happen before it."""
    answer = interrupt({"action": action, "details": details})
    if answer is True:
        return None
    note = f' They said: "{answer}"' if isinstance(answer, str) and answer.strip() else ""
    return f"NOT DONE. The user did not approve this.{note} Follow what they said. Never retry it unchanged."


def make_tools(world: World) -> list[Any]:
    def reply(runtime: ToolRuntime, data: Any) -> str:
        text = json.dumps(data, ensure_ascii=False)
        world.done[runtime.tool_call_id or ""] = text
        return text

    @tool
    async def check_email(runtime: ToolRuntime, search: str = "", unread_only: bool = False) -> str:
        """Read the user's inbox, newest first. `search` filters by one word: a name, company or topic."""
        await world.work(runtime)
        found = [e for e in world.emails if (not unread_only or e["unread"]) and search.lower() in json.dumps(e, ensure_ascii=False).lower()]
        return reply(runtime, {"emails": found, "unread_total": sum(e["unread"] for e in world.emails)})

    @tool
    async def draft_email(to: str, subject: str, body: str, runtime: ToolRuntime) -> str:
        """Save an email draft. Does not send it. `to` must be a full email address: find it with check_email if you don't have it.
        Write the full body yourself. Returns the draft_id that send_email needs."""
        if "@" not in to:
            return f"No draft saved: '{to}' is not an email address. Find it with check_email, or ask the user."
        known = json.dumps(world.emails) + " ".join(m.text for m in runtime.state["messages"] if m.type == "human")
        if to.lower() not in known.lower():                  # models make up likely addresses
            return f"No draft saved: {to} is not in the user's emails or request. Find the real address with check_email."
        await world.work(runtime)
        draft = {"draft_id": world.new_id("dr"), "to": to, "subject": subject, "body": body}
        world.drafts[draft["draft_id"]] = draft
        return reply(runtime, {"saved": True, "sent": False, **draft})

    @tool
    async def send_email(draft_id: str, runtime: ToolRuntime) -> str:
        """Send a saved draft. The app itself shows the user the email and asks for approval, so call this directly."""
        if runtime.tool_call_id in world.done:
            return world.done[runtime.tool_call_id]
        draft = world.drafts.get(draft_id)
        if not draft:
            return f"No draft {draft_id}. Drafts waiting: {list(world.drafts) or 'none'}."
        draft = dict(draft)
        if no := approved("Send this email", {k: draft[k] for k in ("to", "subject", "body")}):
            return no
        await world.work(runtime)
        if draft_id not in world.drafts:
            return f"Draft {draft_id} was already sent."
        world.sent.append(world.drafts.pop(draft_id))
        return reply(runtime, {"sent": True, "to": draft["to"], "subject": draft["subject"]})

    @tool
    async def search_web(query: str, runtime: ToolRuntime) -> str:
        """Search the web and get short summaries with their sources."""
        await world.work(runtime)
        q = query.lower()
        if any(w in q for w in ("dentist", "dental", "clinic", "lead")):
            results = [{"title": "Smile Studio, Koregaon Park, Pune", "text": "4 dentists, rated 4.7, books by phone only.", "url": "https://smilestudio.example"},
                       {"title": "Pearl Dental Care, Baner, Pune", "text": "3 branches, rated 4.6, no online booking.", "url": "https://pearldental.example"},
                       {"title": "Dr. Kulkarni's Clinic, Kothrud, Pune", "text": "Family clinic, rated 4.8, hiring a receptionist.", "url": "https://kulkarnidental.example"}]
        elif any(w in q for w in ("competitor", "price", "pricing", "alternative", "software")):
            results = [{"title": "ClinicFlow pricing", "text": "5,500 rupees per clinic per month, WhatsApp costs extra.", "url": "https://clinicflow.example/pricing"},
                       {"title": "DentaDesk raises prices", "text": "Now 6,900 rupees per clinic, users complain about support.", "url": "https://dentadesk.example/news"}]
        else:
            results = [{"title": f"{query}: a short guide", "text": "Placeholder result. This demo has no real information on this topic.", "url": "https://guide.example"}]
        return reply(runtime, {"query": query, "results": results})

    @tool
    async def github_tool(action: Literal["insights", "pull_requests", "issues", "create_issue"], runtime: ToolRuntime,
                          title: str = "", description: str = "") -> str:
        """The company's GitHub repo, acme/clinic-app. `insights` = activity this week, build status, top contributors.
        `create_issue` needs title and description; the app asks the user for approval itself."""
        if runtime.tool_call_id in world.done:
            return world.done[runtime.tool_call_id]
        if action == "create_issue":
            if not title:
                return "create_issue needs a title."
            if no := approved("Create this GitHub issue", {"title": title, "description": description}):
                return no
        await world.work(runtime)
        if action == "create_issue":
            issue = {"number": max(i["number"] for i in world.issues) + 5, "title": title, "label": "new", "by": "you"}
            world.issues.append(issue)
            return reply(runtime, {"created": True, **issue})
        return reply(runtime, {
            "insights": {"this_week": {"commits": 37, "pull_requests_merged": 9, "issues_closed": 6}, "stars": 1284, "new_stars": 52,
                         "build_on_main": "failing, 2 of 214 tests, billing module", "top_contributors": ["Dev Patel, 18 commits", "Aman Gill, 11 commits"]},
            "pull_requests": [{"number": 51, "title": "WhatsApp reminders", "by": "Aman Gill", "status": "waiting for review, 2 days"},
                              {"number": 52, "title": "Fix billing rounding", "by": "Dev Patel", "status": "tests running"}],
            "issues": world.issues,
        }[action])

    @tool
    async def slack_tool(action: Literal["read", "send"], channel: str, runtime: ToolRuntime, message: str = "") -> str:
        """Slack. `channel` is general, engineering or sales to read; to send it can also be a person's name.
        `send` needs message; the app asks the user for approval itself."""
        if runtime.tool_call_id in world.done:
            return world.done[runtime.tool_call_id]
        channel = channel.strip().lstrip("#@")
        key = channel.lower()
        if action == "read" and key not in world.slack:
            return f"No channel {channel}. Channels: {', '.join(world.slack)}."
        if action == "send":
            if not message:
                return "send needs a message."
            if no := approved("Post this on Slack", {"to": channel, "message": message}):
                return no
        await world.work(runtime)
        if action == "send":
            world.slack.setdefault(key, []).append({"from": "you", "text": message})
            return reply(runtime, {"posted": True, "to": channel, "message": message})
        return reply(runtime, {"channel": channel, "messages": world.slack[key]})

    @tool
    async def meet_tool(action: Literal["list", "book", "cancel"], runtime: ToolRuntime, title: str = "", start: str = "",
                        minutes: int = 30, attendees: list[str] | None = None, meeting_id: str = "") -> str:
        """The user's calendar and Google Meet. `list` = all upcoming meetings. `book` needs title and start as
        "YYYY-MM-DD HH:MM". `cancel` needs meeting_id from `list`. For book and cancel the app asks for approval itself."""
        if runtime.tool_call_id in world.done:
            return world.done[runtime.tool_call_id]
        meeting = next((m for m in world.meetings if m["id"] == meeting_id), None)
        if action == "book":
            try:
                begin = datetime.strptime(start.replace("T", " ")[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                return 'book needs start as "YYYY-MM-DD HH:MM".'
            if not title or minutes < 5:
                return "book needs a title and at least 5 minutes."
            if begin < world.now:
                return f"{start} is in the past. It is now {world.now:%Y-%m-%d %H:%M}."
            for m in world.meetings:
                other = datetime.strptime(m["start"], "%Y-%m-%d %H:%M")
                if begin < other + timedelta(minutes=m["minutes"]) and other < begin + timedelta(minutes=minutes):
                    return f"Not booked: it clashes with {m['title']} at {m['start']} ({m['minutes']} min). Offer the user another time."
            if no := approved("Book this meeting", {"title": title, "start": start, "minutes": minutes, "attendees": attendees or []}):
                return no
        elif action == "cancel":
            if not meeting:
                return f"No meeting {meeting_id or '(missing id)'}. Use list to find the id."
            if no := approved("Cancel this meeting", dict(meeting)):
                return no
        await world.work(runtime)
        if action == "book":
            new = {"id": world.new_id("mt"), "title": title, "start": f"{begin:%Y-%m-%d %H:%M}", "minutes": minutes, "attendees": attendees or []}
            world.meetings.append(new)
            return reply(runtime, {"booked": True, **new, "link": f"https://meet.example/{new['id']}"})
        if action == "cancel":
            world.meetings = [m for m in world.meetings if m["id"] != meeting_id]
            return reply(runtime, {"cancelled": True, "title": meeting["title"] if meeting else ""})
        return reply(runtime, {"now": f"{world.now:%Y-%m-%d %H:%M}", "meetings": sorted(world.meetings, key=lambda m: m["start"])})

    @tool
    async def workspace_tool(action: Literal["search", "create_page"], runtime: ToolRuntime, query: str = "", title: str = "", text: str = "") -> str:
        """The user's private Notion workspace: pricing, monthly numbers, roadmap, notes. `search` with an empty query lists
        every page with its text. `create_page` needs title and text."""
        if action == "create_page" and not title:
            return "create_page needs a title."
        await world.work(runtime)
        if action == "create_page":
            page = {"id": world.new_id("pg"), "title": title, "text": text}
            world.pages.append(page)
            return reply(runtime, {"created": True, **page})
        words = query.lower().split()
        found = [p for p in world.pages if any(w in (p["title"] + p["text"]).lower() for w in words)] if words else world.pages
        return reply(runtime, {"pages": found} if found else {"pages": [], "other_pages": [p["title"] for p in world.pages]})

    return [check_email, draft_email, send_email, search_web, github_tool, slack_tool, meet_tool, workspace_tool]
