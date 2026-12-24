"""Connect and disconnect: gets a real login link for every connector, then removes only the connection it made."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from cli import composio
from connectors import CONNECTORS


def connect_then_disconnect(app):
    link, code, seconds = composio("link", app, "--no-wait", "--no-browser")
    if code:
        return app, {"link": link, "removed": False}
    _, code, _ = composio("connections", "remove", link["connected_account_id"], "--yes")
    return app, {"link": link, "removed": code == 0, "seconds": seconds}


@pytest.fixture(scope="module")
def results():
    connected, _, _ = composio("connections", "list")
    free = [app for app in CONNECTORS if app not in connected]
    with ThreadPoolExecutor(5) as pool:
        found = dict(pool.map(connect_then_disconnect, free))
    found["left"], _, _ = composio("connections", "list")
    return found


@pytest.mark.parametrize("app", CONNECTORS)
def test_connect_link_then_disconnect(results, app):
    if app not in results:
        pytest.skip(f"{app} is really connected, so it is left alone")
    link = results[app]["link"]
    assert link["redirect_url"].startswith("https://connect.composio.dev/"), link
    assert results[app]["removed"]
    assert link["connected_account_id"] not in str(results["left"])
