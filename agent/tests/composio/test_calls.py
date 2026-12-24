"""Calls tools the way the agent will: a real read with no login, a refused call, and previews that send nothing."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from cli import composio

PREVIEWS = {
    "GMAIL_CREATE_EMAIL_DRAFT": {"recipient_email": "test@example.com", "subject": "Test", "body": "Hello"},
    "GOOGLECALENDAR_CREATE_EVENT": {"summary": "Gym", "start_datetime": "2026-12-26T07:00:00", "timezone": "Asia/Kolkata", "event_duration_minutes": 45},
    "SLACK_CHAT_POST_MESSAGE": {"channel": "C000", "markdown_text": "Test"},
    "GITHUB_CREATE_AN_ISSUE": {"owner": "example", "repo": "example", "title": "Test"},
}


def test_real_call_works():
    answer, code, _ = composio("execute", "HACKERNEWS_GET_USER", "-d", '{"username": "pg"}')
    assert code == 0 and answer["successful"], answer


def test_four_calls_at_once():
    with ThreadPoolExecutor(4) as pool:
        users = ["pg", "dang", "tptacek", "jacquesm"]
        answers = list(pool.map(lambda u: composio("execute", "HACKERNEWS_GET_USER", "-d", json.dumps({"username": u})), users))
    assert all(answer and answer["successful"] for answer, _, _ in answers)


def test_wrong_input_is_refused():
    answer, code, _ = composio("execute", "HACKERNEWS_GET_USER", "-d", '{"nickname": "pg"}')
    assert code != 0 and not (answer or {}).get("successful")


def test_app_that_is_not_connected_is_refused():
    connected, _, _ = composio("connections", "list")
    if "linear" in connected:
        pytest.skip("linear is connected on this account")
    answer, code, _ = composio("execute", "LINEAR_WHO_AM_I", "-d", "{}")
    assert code != 0 and "NoActiveConnection" in answer["slug"]


@pytest.mark.parametrize("slug", PREVIEWS)
def test_preview_accepts_our_input(slug):
    answer, code, _ = composio("execute", slug, "--dry-run", "--skip-connection-check", "-d", json.dumps(PREVIEWS[slug]))
    assert code == 0, answer
