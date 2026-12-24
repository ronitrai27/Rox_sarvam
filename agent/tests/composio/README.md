# Composio tests

What we checked on Dec 24, 2026 with the Composio CLI 0.6.9. Nothing was sent, posted or signed in to.

## Run
From `agent/`, after `composio login`:

```
uv run pytest tests/composio -q
cd tests/composio && uv run python measure.py
```

| File | What it checks |
|---|---|
| `connectors.py` | The 18 connectors, the tools picked from each, and which ones need the user's yes |
| `test_catalog.py` | Every picked tool exists, is not deprecated, and the app has one-click login |
| `test_calls.py` | A real call, four at once, bad input refused, unconnected app refused, previews of writes |
| `test_connect.py` | A login link for every connector, then disconnect. Skips apps that are really connected |
| `measure.py` | How much model context the tools use (estimate: 4 characters per token) |

## Connectors
| Group | Apps |
|---|---|
| First, for the demo | Gmail, Google Calendar, Google Tasks, Notion, Slack, Calendly |
| Next | Google Docs, Google Drive, Google Sheets, Outlook, Linear, Jira, GitHub, Todoist |
| If there is time | Trello, Splitwise, LinkedIn, Apollo |

Left out: Zoom (its create tool alone is about 8,300 tokens, and Calendar can add a Meet link for Google Workspace accounts), WhatsApp (business accounts only), X (no shared login), Discord (its user login cannot send messages). Swiggy, Zomato, Uber: no toolkit under those names.

## Findings
1. **OAuth, not MCP.** 17 of 18 use Composio's own OAuth app, so we register nothing. Apollo needs the user's API key. MCP is offered too, but a direct HTTP call from Rust keeps every call behind our login, budget and approval checks.
2. **Connect** is a link that opens the app's own login. **Disconnect** is one delete call; add `revoke_on_delete=true` to also cancel the access at the provider.
3. **Google shows "Composio", not "ROX",** and the default Gmail login also asks for contacts, birthday, addresses and phone numbers. Set narrower scopes in our own auth config. Showing our name needs our own Google app.
4. **Composio's labels do not separate sending from drafting.** Both are `createHint`. Rust needs its own list: `NEEDS_YES`.
5. **All tools together are about 79,000 tokens.** Give each agent only the tools of connected apps that its task needs.
6. Use the ROX user id for each person, never `default`, or users could reach each other's accounts.
7. The free plan has 10,000 tool calls a month. Shared login apps also have their own rate limits.

## Not tested
A real login, a real Gmail or Calendar call, and disconnecting a live account: someone has to sign in first. The Sarvam model choosing between these tools: there is no Sarvam key yet.
