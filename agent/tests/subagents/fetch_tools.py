"""Reads the real definitions of the connector tools from Composio and writes a short version to tools.json. It runs no tool."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
FULL = HERE.parents[1] / "out" / "tools_full.json"
sys.path.insert(0, str(HERE.parent / "composio"))

from cli import composio
from connectors import CONNECTORS

DROP = {"title", "examples", "example", "human_parameter_name", "human_parameter_description", "file_uploadable"}


def first_sentence(text, limit=140):
    return re.split(r"(?<=[.!?])\s", text.strip())[0][:limit]


def shorten(schema):
    if isinstance(schema, list):
        return [shorten(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    short = {}
    for key, value in schema.items():
        if key == "properties":
            short[key] = {name: shorten(field) for name, field in value.items()}
        elif key == "description" and isinstance(value, str):
            short[key] = first_sentence(value)
        elif key not in DROP and value is not None:
            short[key] = shorten(value)
    return short


def read(slug):
    answer, _, _ = composio("tools", "info", slug)
    return slug, {"description": answer["description"], "schema": answer["inputSchema"]}


def main():
    slugs = [slug for tools in CONNECTORS.values() for slug in tools]
    with ThreadPoolExecutor(8) as pool:
        full = dict(pool.map(read, slugs))
    short = {slug: {"description": first_sentence(t["description"], 200), "schema": shorten(t["schema"])} for slug, t in full.items()}
    FULL.parent.mkdir(exist_ok=True)
    FULL.write_text(json.dumps(full), encoding="utf-8")
    (HERE / "tools.json").write_text(json.dumps(short, indent=1), encoding="utf-8")
    print(f"{len(slugs)} tools, {len(json.dumps(full)) // 1000} KB in full, {len(json.dumps(short)) // 1000} KB shortened")


if __name__ == "__main__":
    main()
