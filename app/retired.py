"""Dishes of the Wikidata import that the owner does not want in the game (`retired_dishes.json`).

Wikidata's "food from France" holds several hundred local cheeses. The famous ones stay; the
others are listed here. Migration 4 hides the listed dishes of an existing catalogue (they keep
their answers and the admin can put any of them back), and the Wikidata import no longer creates
them in a new one.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .text import title_norm

DATA = Path(__file__).with_name("retired_dishes.json")


def load() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _split(entries: list[dict] | None):
    entries = load() if entries is None else entries
    qids = {e["qid"] for e in entries if e.get("qid")}
    slugs = {e["slug"] for e in entries}
    # A name alone identifies an entry only when it has no QID: two different Wikidata items can
    # share a name (the cheese « Colombier » is listed, the cake « Colombier » is not).
    names = {title_norm(e["title"]) for e in entries if not e.get("qid")}
    return entries, qids, slugs, names


def import_filter(entries: list[dict] | None = None):
    """For the Wikidata import: tells whether a new item (QID, title) is a listed dish."""
    _, qids, _, names = _split(entries)
    return lambda qid, title: qid in qids or title_norm(title) in names


def hide_listed(conn, entries: list[dict] | None = None) -> dict:
    """Hide the listed dishes that came from Wikidata and are active. Call inside a transaction.

    A dish is recognised by its QID or by the slug it has on the live site, where two dishes can
    bear the same name. A dish added by hand or proposed by a visitor is never touched. Running it
    again hides nothing more, and it never changes a dish the admin already hid, merged or rejected.
    """
    entries, qids, slugs, _ = _split(entries)
    summary = {"listed": len(entries), "hidden": 0}
    now = int(time.time())
    rows = conn.execute(
        "SELECT id, qid, slug FROM dishes WHERE source = 'wikidata' AND status = 'active'").fetchall()
    for row in rows:
        if row["qid"] in qids or row["slug"] in slugs:
            conn.execute("UPDATE dishes SET status = 'hidden', updated_at = ? WHERE id = ?", (now, row["id"]))
            summary["hidden"] += 1
    return summary
