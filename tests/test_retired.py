"""The dishes taken out of the game (app/retired_dishes.json): the list itself, how it reaches a
catalogue (migration 4) and how the Wikidata import treats a listed dish."""
import json
import re

import httpx
import pytest

from app import curated, db, importer, retired, services
from app.text import title_norm
from tests.test_importer import handler_factory

ENTRIES = retired.load()
# Cheeses everybody knows: they must stay in the game.
FAMOUS = ["Camembert", "Camembert de Normandie", "Brie de Meaux", "Roquefort", "Comté", "Reblochon", "Munster",
          "Maroilles", "Cantal", "Saint-nectaire", "Époisses", "Mont d'Or", "Morbier", "Beaufort", "Raclette",
          "Fourme d'Ambert", "Bleu d'Auvergne", "Pont-l'évêque", "Livarot", "Mimolette", "Ossau-iraty",
          "Crottin de Chavignol", "Sainte-maure de Touraine", "Emmental", "Brocciu", "Cancoillotte"]


def test_the_list_is_well_formed():
    assert len(ENTRIES) >= 100
    slugs, qids = set(), set()
    for e in ENTRIES:
        assert set(e) <= {"title", "slug", "qid"} and e["title"] == e["title"].strip() and title_norm(e["title"]), e
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", e["slug"]) and e["slug"] not in slugs, e
        slugs.add(e["slug"])
        if "qid" in e:
            assert re.fullmatch(r"Q[1-9]\d*", e["qid"]) and e["qid"] not in qids, e
            qids.add(e["qid"])


def test_the_famous_cheeses_are_not_in_the_list():
    names = {title_norm(e["title"]) for e in ENTRIES}
    assert [name for name in FAMOUS if title_norm(name) in names] == []
    is_retired = retired.import_filter()
    assert [name for name in FAMOUS if is_retired(None, name)] == []


def test_no_hand_picked_dish_is_in_the_list():
    names = {title_norm(e["title"]) for e in ENTRIES}
    qids = {e["qid"] for e in ENTRIES if "qid" in e}
    clash = [e["title"] for e in curated.load()
             if e.get("qid") in qids or any(title_norm(n) in names for n in (e["title"], *e.get("aliases", [])))]
    assert clash == []


SAMPLE = [{"title": "Anneau du Vic-Bilh", "slug": "anneau-du-vic-bilh", "qid": "Q500"},
          {"title": "Tomme de Rilhac", "slug": "tomme-de-rilhac"},
          {"title": "Colombier", "slug": "colombier", "qid": "Q503"}]


def add(conn, title, **kw):
    kw.setdefault("source", "wikidata")
    return services.create_dish(conn, title=title, description="Fromage.", **kw)


def statuses(conn):
    return {r["slug"]: r["status"] for r in conn.execute("SELECT slug, status FROM dishes")}


def test_hide_listed_hides_by_qid_and_by_slug(conn):
    by_qid = add(conn, "Anneau du Vic Bilh (fromage)", qid="Q500")  # renamed since: the QID still tells
    add(conn, "Tomme de Rilhac", qid="Q501")  # no QID in the list: the slug tells
    add(conn, "Roquefort", qid="Q502")
    conn.execute("INSERT INTO votes(dish_id, category_id, visitor_id, ip_hash, created_at) "
                 "SELECT ?, id, 'v', 'i', 1 FROM categories LIMIT 1", (by_qid,))
    assert retired.hide_listed(conn, SAMPLE) == {"listed": 3, "hidden": 2}
    assert statuses(conn) == {"anneau-du-vic-bilh-fromage": "hidden", "tomme-de-rilhac": "hidden",
                              "roquefort": "active"}
    # Nothing is deleted: the hidden dish keeps its answers.
    assert conn.execute("SELECT COUNT(*) FROM votes WHERE dish_id = ?", (by_qid,)).fetchone()[0] == 1
    assert retired.hide_listed(conn, SAMPLE) == {"listed": 3, "hidden": 0}


def test_hide_listed_tells_two_dishes_of_the_same_name_apart(conn):
    add(conn, "Colombier", qid="Q503")  # the cheese, listed
    add(conn, "Colombier", qid="Q504")  # the cake: same name, another item, slug colombier-2
    assert retired.hide_listed(conn, SAMPLE)["hidden"] == 1
    assert statuses(conn) == {"colombier": "hidden", "colombier-2": "active"}


def test_hide_listed_only_touches_active_dishes_of_the_wikidata_import(conn):
    add(conn, "Tomme de Rilhac", source="manual")
    add(conn, "Anneau du Vic-Bilh", source="user", status="pending")
    for n, status in enumerate(["pending", "flagged", "rejected", "merged"]):
        add(conn, f"Autre {n}", qid=f"Q50{n}", status=status)
    before = [tuple(r) for r in conn.execute("SELECT id, status, updated_at FROM dishes ORDER BY id")]
    assert retired.hide_listed(conn, SAMPLE) == {"listed": 3, "hidden": 0}
    assert [tuple(r) for r in conn.execute("SELECT id, status, updated_at FROM dishes ORDER BY id")] == before


def test_a_hidden_dish_leaves_the_public_site(client, conn):
    add(conn, "Tomme de Rilhac", qid="Q501")
    add(conn, "Roquefort", qid="Q502")
    assert client.get("/plat/tomme-de-rilhac").status_code == 200
    with db.Tx(conn):
        retired.hide_listed(conn, SAMPLE)
    assert client.get("/plat/tomme-de-rilhac").status_code == 404
    assert [i["dish"]["title"] for i in services.browse(conn, q="")["items"]] == ["Roquefort"]
    assert client.get("/healthz").json()["active_dishes"] == 1


# ---------------------------------------------------------------- migration 4

def old_catalogue(tmp_path, version=3):
    path = tmp_path / "live.sqlite3"
    db.migrate(path)
    conn = db.connect(path)
    add(conn, "Anneau du Vic-Bilh", qid="Q500")
    add(conn, "Roquefort", qid="Q502")
    add(conn, "Tomme de Rilhac", source="manual")
    conn.execute(f"PRAGMA user_version = {version}")
    return path, conn


def test_migration_4_hides_the_listed_dishes_once(tmp_path, monkeypatch):
    monkeypatch.setattr(retired, "load", lambda: SAMPLE)
    path, conn = old_catalogue(tmp_path)
    try:
        assert db.migrate(path) == 4
        assert statuses(conn) == {"anneau-du-vic-bilh": "hidden", "roquefort": "active", "tomme-de-rilhac": "active"}
        log = conn.execute("SELECT detail FROM audit_log WHERE action = 'hide_retired'").fetchall()
        assert [json.loads(r["detail"]) for r in log] == [{"listed": 3, "hidden": 1}]
        # The admin puts it back: no later start hides it again.
        conn.execute("UPDATE dishes SET status = 'active'")
        assert db.migrate(path) == 4
        assert set(statuses(conn).values()) == {"active"}
    finally:
        conn.close()


def test_migration_4_with_the_real_list_keeps_the_famous_cheeses(tmp_path):
    path = tmp_path / "live.sqlite3"
    db.migrate(path)
    conn = db.connect(path)
    try:
        for e in ENTRIES:  # first, so that each one gets the slug it has on the live site
            dish_id = add(conn, e["title"], qid=e.get("qid"))
            conn.execute("UPDATE dishes SET slug = ? WHERE id = ?", (e["slug"], dish_id))
        for n, name in enumerate(FAMOUS):
            add(conn, name, qid=f"Q9{n:05d}")
        conn.execute("PRAGMA user_version = 3")
        assert db.migrate(path) == 4
        count = dict(conn.execute("SELECT status, COUNT(*) FROM dishes GROUP BY status").fetchall())
        assert count == {"active": len(FAMOUS), "hidden": len(ENTRIES)}
    finally:
        conn.close()


def test_migration_4_on_an_empty_catalogue_does_nothing(tmp_path):
    path = tmp_path / "fresh.sqlite3"
    assert db.migrate(path) == 4
    conn = db.connect(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 0
    finally:
        conn.close()


def test_migration_4_is_all_or_nothing(tmp_path, monkeypatch):
    path, conn = old_catalogue(tmp_path)
    monkeypatch.setattr(retired, "load", lambda: SAMPLE + [{"title": "Sans slug"}])
    try:
        with pytest.raises(KeyError):
            db.migrate(path)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        assert set(statuses(conn).values()) == {"active"}
    finally:
        conn.close()


# ---------------------------------------------------------------- Wikidata import

def run_import(conn, tmp_path):
    client = importer.make_client(httpx.MockTransport(handler_factory([])))
    with client:
        return importer.run_import(conn, client=client, images_dir=tmp_path / "images", enrich=False, images=False)


def test_wikidata_import_does_not_create_a_listed_dish(conn, tmp_path, monkeypatch):
    # Q6 in the fixture is Brie de Meaux; ratatouille is listed by name only.
    monkeypatch.setattr(retired, "load", lambda: [{"title": "Un autre nom", "slug": "x", "qid": "Q6"},
                                                  {"title": "Ratatouilles", "slug": "y"}])
    summary = run_import(conn, tmp_path)
    assert summary["created"] == 2 and summary["retired_skipped"] == 2
    assert sorted(statuses(conn)) == ["cassoulet", "quiche-lorraine"]
    again = run_import(conn, tmp_path)
    assert again["created"] == 0 and again["retired_skipped"] == 2


def test_wikidata_import_does_not_go_by_the_name_of_an_entry_that_has_a_qid(conn, tmp_path, monkeypatch):
    # « Cassoulet » with another QID is listed: the item Q1 of the same name is another dish.
    monkeypatch.setattr(retired, "load", lambda: [{"title": "Cassoulet", "slug": "cassoulet", "qid": "Q777"}])
    summary = run_import(conn, tmp_path)
    assert summary["created"] == 4 and summary["retired_skipped"] == 0


def test_wikidata_import_keeps_a_listed_dish_the_admin_put_back(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(retired, "load", lambda: [{"title": "Brie de Meaux", "slug": "brie-de-meaux", "qid": "Q6"}])
    add(conn, "Brie", qid="Q6")  # active again by the admin's choice, with an old title
    summary = run_import(conn, tmp_path)
    assert summary["retired_skipped"] == 0 and summary["created"] == 3 and summary["updated"] == 1
    row = conn.execute("SELECT title, status FROM dishes WHERE qid = 'Q6'").fetchone()
    assert (row["title"], row["status"]) == ("Brie de Meaux", "active")
