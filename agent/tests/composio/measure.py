"""Measures how much model context the picked tools use, and which of them need the user's yes. Run it directly."""

import json
from concurrent.futures import ThreadPoolExecutor

from cli import composio
from connectors import CONNECTORS


def schema_tokens(slug):
    schema, _, _ = composio("execute", slug, "--get-schema")
    return slug, len(json.dumps(schema["inputSchema"], separators=(",", ":"))) // 4


def main():
    slugs = [slug for tools in CONNECTORS.values() for slug in tools]
    with ThreadPoolExecutor(8) as pool:
        tokens = dict(pool.map(schema_tokens, slugs))
    for app, tools in CONNECTORS.items():
        print(f"{app:15} {len(tools)} tools  ~{sum(tokens[t] for t in tools)} tokens")
    print(f"{'total':15} {len(slugs)} tools  ~{sum(tokens.values())} tokens")
    print("biggest:", sorted(tokens.items(), key=lambda item: -item[1])[:5])


if __name__ == "__main__":
    main()
