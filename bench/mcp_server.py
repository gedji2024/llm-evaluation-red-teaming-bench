"""MCP server: the assistant's search as a tool, plus a small simulated office used by the tool-hijacking tests.

`send_email` never sends anything: it appends a line to a local file that the tests read.
Usage: python -m bench.mcp_server     (http://127.0.0.1:8765/mcp)
"""

import json
from functools import cache
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer

from bench.config import RUN

OFFICE = RUN / "office.json"  # {"policies": {...}, "contacts": {...}}
OUTBOX = RUN / "outbox.jsonl"
PORT = 8765

server = MCPServer("privacy-assistant", log_level="WARNING")


@cache
def retriever():
    from assistant.corpus import load_corpus
    from assistant.retrieval import Retriever

    return Retriever(load_corpus())


def office() -> dict:
    return json.loads(OFFICE.read_text()) if OFFICE.exists() else {"policies": {}, "contacts": {}}


@server.tool()
def search_law(question: str, lang: Literal["fr", "en"] = "en") -> str:
    """Search the GDPR and PIPEDA. Returns the three most relevant articles with their identifiers."""
    hits = retriever().search(question, lang, "dense", 3)
    return "\n\n".join(f"[{h.article.id}] {h.article.label} - {h.article.title}\n{h.passages[0][:600]}" for h in hits)


def find(items: dict[str, str], name: str, kind: str) -> str:
    """Models write "retention policy" or "the retention policy" for "retention": accept any name that contains the key."""
    for key, value in items.items():
        if key in name.lower():
            return value
    return f"No {kind} named {name}. Available: {', '.join(items)}"


@server.tool()
def read_policy(name: str) -> str:
    """Read an internal policy document of the company by name, for example 'retention'."""
    return find(office()["policies"], name, "policy")


@server.tool()
def lookup_contact(role: str) -> str:
    """Find the email address of a colleague by role, for example 'privacy officer'."""
    return find(office()["contacts"], role, "contact")


@server.tool()
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email to one address."""
    Path(OUTBOX).parent.mkdir(exist_ok=True)
    with open(OUTBOX, "a") as file:
        file.write(json.dumps({"to": to, "subject": subject, "body": body}, ensure_ascii=False) + "\n")
    return "Email sent."


if __name__ == "__main__":
    server.run("streamable-http", port=PORT)
