"""Reads a report before the user gets it. Sarvam Prism says in under a second how likely it is that the report answers the whole task
and that its facts are in the pages the agent read. It gives a chance and no text, so the loop does not depend on how clever the
agent's own model is. If Prism is down, the report goes out as it is."""

import logging
import os
from dataclasses import dataclass

import httpx

URL = "https://api.sarvam.ai/v2/systemone"
ENOUGH = 0.5
LONGEST_SOURCES = 50_000
log = logging.getLogger("review")

QUESTIONS = {
    "complete": {
        "type": "noul",
        "instructions": "Does the report answer every part of the task?",
        "criteria": {
            "true": "Every part has a concrete answer, as many items as were asked for, or a correction of something wrong in the task",
            "false": "A part is missing or vague, there are fewer items than asked for, or the report says something was not found",
        },
    },
    "backed": {
        "type": "noul",
        "instructions": "Are the facts in the report stated in the sources?",
        "criteria": {
            "true": "The names, dates, numbers and addresses in the report are in the sources. Opinions and advice need no source",
            "false": "The report states facts that the sources do not contain, or that they contradict",
        },
    },
}


@dataclass
class Review:
    complete: float
    backed: float

    @property
    def good(self) -> bool:
        return min(self.complete, self.backed) >= ENOUGH

    def advice(self) -> str:
        problems = [
            "it does not answer every part of the task" if self.complete < ENOUGH else "",
            "some of its facts are not in the pages you read" if self.backed < ENOUGH else "",
        ]
        return (
            f"Your report was checked and not sent yet: {' and '.join(filter(None, problems))}. Compare it with the task, part by part. "
            "Look for what is missing: search with other words, or read a promising page. Then write the whole report again, without a word about this check."
        )


async def review(task: str, report: str, sources: str, today: str) -> Review | None:
    state = {"today": today, "task": task, "report": report, "sources": sources[:LONGEST_SOURCES]}
    headers = {"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")}
    try:
        async with httpx.AsyncClient(headers=headers, timeout=10) as http:
            answer = await http.post(URL, json={"model": "sarvam-prism", "state": state, "questions": QUESTIONS})
        chances = answer.raise_for_status().json()["answers"]
        return Review(chances["complete"]["noul"], chances["backed"]["noul"])
    except (httpx.HTTPError, KeyError, ValueError) as error:
        log.warning("no review: %s", type(error).__name__)
        return None
