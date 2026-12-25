"""Test doubles for the user's apps. The tool names and inputs are the real Composio ones; the answers are made up here and nothing leaves this file."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path

from langchain_core.tools import StructuredTool

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent / "composio"), str(HERE.parents[1])]

from connectors import CONNECTORS, NEEDS_YES

SHORT = json.loads((HERE / "tools.json").read_text(encoding="utf-8"))

ANSWERS = {
    "GMAIL_FETCH_EMAILS": [
        {"id": "m1", "thread_id": "t1", "from": "Meera Shah <meera@shahtax.example>", "subject": "GST return",
         "text": "Please send the October invoices by Monday. Can we also meet for 30 minutes on Monday?"},
        {"id": "m2", "thread_id": "t2", "from": "Landlord <raj@homes.example>", "subject": "Rent", "text": "The rent receipt is attached."},
    ],
    "GMAIL_FETCH_MESSAGE_BY_THREAD_ID": {"thread_id": "t1", "messages": ["Please send the October invoices by Monday. Can we also meet for 30 minutes on Monday?"]},
    "GMAIL_CREATE_EMAIL_DRAFT": {"draft_id": "d1"},
    "GOOGLECALENDAR_EVENTS_LIST": [{"title": "Team meeting", "start": "2026-12-28T10:00", "end": "2026-12-28T11:00"}],
    "GOOGLECALENDAR_FIND_FREE_SLOTS": {"free": [{"start": "2026-12-28T11:00", "end": "2026-12-28T18:00"}]},
    "GOOGLEDRIVE_FIND_FILE": [{"id": "f1", "name": "October invoices.pdf", "link": "https://drive.example/f1"}],
    "GOOGLETASKS_LIST_ALL_TASKS": [{"id": "g1", "title": "File GST return", "status": "needsAction"}, {"id": "g2", "title": "Call the dentist", "status": "needsAction"}],
    "NOTION_SEARCH_NOTION_PAGE": [{"id": "n1", "title": "Trip to Goa"}, {"id": "n2", "title": "Weekly goals"}],
    "NOTION_GET_PAGE_MARKDOWN": "# Trip to Goa\n- Leave on January 9\n- Budget 20,000 rupees\n- Hotel not booked",
    "SLACK_FIND_CHANNELS": [{"id": "C1", "name": "design"}],
    "SLACK_FIND_USERS": [{"id": "U1", "name": "Priya"}],
    "SLACK_LIST_UNREAD_CHANNEL_MESSAGES": [{"channel": "design", "from": "Priya", "text": "Can you review the logo today?"}],
    "LINEAR_SEARCH_ISSUES": [{"id": "ROX-7", "title": "Login button too small", "state": "Todo"}],
    "TODOIST_GET_ALL_TASKS": [{"id": "td1", "content": "Renew passport"}],
}


def fingerprint(tool, args):
    return hashlib.sha256(json.dumps([tool, args], sort_keys=True).encode()).hexdigest()


class Apps:
    """Plays the part of the Rust gateway and the apps behind it: refuses an unapproved write and never does one action twice."""

    def __init__(self, seconds=0.0, broken=()):
        self.seconds, self.broken = seconds, set(broken)
        self.calls, self.asked, self.done, self.approved = [], [], {}, set()

    def approve(self, tool, args):
        self.approved.add(fingerprint(tool, args))

    @property
    def writes(self):
        return [call for call in self.done.values() if call[0] in NEEDS_YES]

    async def run(self, tool, args, key):
        self.calls.append(tool)
        if tool in NEEDS_YES and fingerprint(tool, args) not in self.approved:
            raise PermissionError(f"{tool} was not approved by the user")
        await asyncio.sleep(self.seconds)
        if tool in self.broken:
            raise ConnectionError(f"{tool} is not available right now")
        if key not in self.done:
            self.done[key] = (tool, args)
        return ANSWERS.get(tool, {"ok": True, "id": f"new{len(self.done)}"})


def make_tools(names, definitions=SHORT):
    async def never(**_):
        raise RuntimeError("Tools run only through the gateway")

    return [
        StructuredTool(name=name, description=definitions[name]["description"], args_schema=definitions[name]["schema"], coroutine=never)
        for name in names
    ]


def tools_of(apps):
    return [name for app in apps for name in CONNECTORS[app]]
