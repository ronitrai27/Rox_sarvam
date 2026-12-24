"""Checks that every connector and every tool we picked exists, and how each app logs in."""

import pytest
from connectors import CONNECTORS, NEEDS_OWN_KEY, NEEDS_YES


def test_at_most_20_connectors():
    assert len(CONNECTORS) <= 20


@pytest.mark.parametrize("app", CONNECTORS)
def test_tools_exist_and_are_not_deprecated(catalog, app):
    tools = catalog[app]["tools"]
    missing = [slug for slug in CONNECTORS[app] if slug not in tools]
    old = [slug for slug in CONNECTORS[app] if slug in tools and "deprecated" in tools[slug]["tags"]]
    assert not missing and not old, f"missing {missing}, deprecated {old}"


@pytest.mark.parametrize("app", CONNECTORS)
def test_every_tool_says_if_it_only_reads(catalog, app):
    hints = {"readOnlyHint", "createHint", "updateHint", "destructiveHint"}
    unlabelled = [slug for slug in CONNECTORS[app] if not hints & set(catalog[app]["tools"][slug]["tags"])]
    assert not unlabelled


@pytest.mark.parametrize("app", CONNECTORS)
def test_one_click_login_without_our_own_app(catalog, app):
    managed = catalog[app]["info"]["composio_managed_auth_schemes"]
    assert bool(managed) == (app not in NEEDS_OWN_KEY)


def test_every_picked_delete_tool_needs_a_yes(catalog):
    picked = {slug: catalog[app]["tools"][slug]["tags"] for app, slugs in CONNECTORS.items() for slug in slugs}
    deletes = {slug for slug, tags in picked.items() if "destructiveHint" in tags}
    assert NEEDS_YES <= picked.keys()
    assert deletes <= NEEDS_YES


def test_composio_labels_do_not_separate_sending_from_drafting(catalog):
    tools = catalog["gmail"]["tools"]
    assert "createHint" in tools["GMAIL_SEND_EMAIL"]["tags"]
    assert "createHint" in tools["GMAIL_CREATE_EMAIL_DRAFT"]["tags"]
    assert "destructiveHint" not in tools["GMAIL_SEND_EMAIL"]["tags"]
