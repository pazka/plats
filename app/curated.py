"""Hand-picked French dishes shipped with the app (`curated_dishes.json`).

Wikidata's "food from France" is mostly cheeses and protected products. This list adds the
cooked dishes it misses. Descriptions were written for this project; a QID is set when the
dish has a Wikidata item, so that the Wikidata importer recognises it instead of adding a twin.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import services
from .text import title_norm

DATA = Path(__file__).with_name("curated_dishes.json")


def load() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def add_missing(conn, entries: list[dict] | None = None) -> dict:
    """Insert the listed dishes the catalogue does not have yet. Idempotent.

    A dish is "already there" when a row of any status has the same normalised title (or one of
    the entry's other names) or the same QID: a dish the admin hid, merged or renamed-and-kept
    under its QID is never brought back. The caller owns the transaction.
    """
    entries = load() if entries is None else entries
    titles = {r["title_norm"] for r in conn.execute("SELECT title_norm FROM dishes")}
    qids = {r["qid"] for r in conn.execute("SELECT qid FROM dishes WHERE qid IS NOT NULL")}
    summary = {"listed": len(entries), "created": 0, "existing": 0}
    for entry in entries:
        norms = {title_norm(name) for name in (entry["title"], *entry.get("aliases", []))}
        qid = entry.get("qid") or None
        if norms & titles or (qid and qid in qids):
            summary["existing"] += 1
            continue
        dish_id = services.create_dish(
            conn, title=entry["title"], description=entry["description"],
            region=entry.get("region", ""), source="manual", qid=qid, wiki_url=entry.get("wiki_url", ""))
        # Hand-written text: a later Wikidata import must not replace it with the item's label.
        conn.execute("UPDATE dishes SET admin_edited = 1 WHERE id = ?", (dish_id,))
        titles |= norms
        if qid:
            qids.add(qid)
        summary["created"] += 1
    return summary
