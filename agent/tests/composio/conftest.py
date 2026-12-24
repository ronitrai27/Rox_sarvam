"""Loads the live tool list of every connector once, six at a time, for all tests."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from cli import composio
from connectors import CONNECTORS


def fetch(app):
    info, _, _ = composio("dev", "toolkits", "info", app)
    tools, _, _ = composio("tools", "list", app, "--limit", "1000")
    return app, {"info": info, "tools": {t["slug"]: t for t in tools or []}}


@pytest.fixture(scope="session")
def catalog():
    with ThreadPoolExecutor(6) as pool:
        return dict(pool.map(fetch, CONNECTORS))
