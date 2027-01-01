"""The hand-picked dishes (app/curated_dishes.json): the list itself, how it reaches a catalogue
(migration 3, `import-curated`) and how the Wikidata import treats a dish added by hand."""
import json
import re

import httpx
import pytest

from app import cli, curated, db, importer, services
from app.text import slugify, title_norm
from tests.test_importer import handler_factory

ENTRIES = curated.load()
ALLOWED_KEYS = {"title", "description", "region", "qid", "wiki_url", "aliases"}


def test_the_list_is_large_and_well_formed():
    assert len(ENTRIES) >= 300
    for e in ENTRIES:
        assert set(e) <= ALLOWED_KEYS and {"title", "description"} <= set(e), e
        assert 2 <= len(e["title"]) <= 120 and e["title"] == e["title"].strip(), e["title"]
        assert e["title"][0] == e["title"][0].upper(), e["title"]
        assert 40 <= len(e["description"]) <= 600 and e["description"] == e["description"].strip(), e["title"]
        assert len(e.get("region", "")) <= 80, e["title"]
        assert re.fullmatch(r"Q[1-9]\d*", e["qid"]) if "qid" in e else True, e["title"]
        assert e.get("wiki_url", "https://fr.wikipedia.org/wiki/x").startswith("https://fr.wikipedia.org/wiki/"), e["title"]
        assert all(isinstance(a, str) and a.strip() for a in e.get("aliases", [])), e["title"]


def test_no_two_entries_are_the_same_dish():
    names, qids, slugs = {}, {}, {}
    for e in ENTRIES:
        for name in (e["title"], *e.get("aliases", [])):
            norm = title_norm(name)
            assert norm and names.setdefault(norm, e["title"]) == e["title"], (name, names[norm])
        if "qid" in e:
            assert qids.setdefault(e["qid"], e["title"]) == e["title"], (e["title"], qids[e["qid"]])
        assert slugs.setdefault(slugify(e["title"]), e["title"]) == e["title"], (e["title"], slugs[slugify(e["title"])])


SAMPLE = [
    {"title": "Bœuf bourguignon", "description": "Bœuf mijoté longuement au vin rouge, lardons et champignons.",
     "region": "Bourgogne", "qid": "Q1", "wiki_url": "https://fr.wikipedia.org/wiki/B%C5%93uf_bourguignon"},
    {"title": "Flammekueche", "description": "Fine pâte à pain garnie de crème, d'oignons et de lardons.",
     "region": "Alsace", "aliases": ["Tarte flambée"]},
    {"title": "Œufs mimosa", "description": "Œufs durs garnis de mayonnaise, le jaune émietté par-dessus."},
]


def titles(conn):
    return sorted(r["title"] for r in conn.execute("SELECT title FROM dishes"))


def test_add_missing_creates_active_hand_written_dishes(conn):
    assert curated.add_missing(conn, SAMPLE) == {"listed": 3, "created": 3, "existing": 0}
    row = conn.execute("SELECT * FROM dishes WHERE title = 'Bœuf bourguignon'").fetchone()
    assert row["source"] == "manual" and row["status"] == "active" and row["admin_edited"] == 1
    assert row["qid"] == "Q1" and row["region"] == "Bourgogne" and row["slug"] == "boeuf-bourguignon"
    assert row["wiki_url"].endswith("/B%C5%93uf_bourguignon") and row["description"].startswith("Bœuf mijoté")
    assert conn.execute("SELECT qid FROM dishes WHERE title = 'Flammekueche'").fetchone()["qid"] is None
    # Found by the public search like any other dish.
    assert [i["dish"]["title"] for i in services.browse(conn, q="mimosa")["items"]] == ["Œufs mimosa"]


def test_add_missing_twice_changes_nothing(conn):
    curated.add_missing(conn, SAMPLE)
    assert curated.add_missing(conn, SAMPLE) == {"listed": 3, "created": 0, "existing": 3}
    assert len(titles(conn)) == 3


@pytest.mark.parametrize("already,kwargs", [
    ("boeufs bourguignons", {}),                      # same name: accents, ligature, plural, case
    ("Daube de Bourgogne", {"qid": "Q1"}),            # same Wikidata item under another name
])
def test_a_dish_already_in_the_catalogue_is_not_added_again(conn, already, kwargs):
    services.create_dish(conn, title=already, description="Déjà là.", source="wikidata", **kwargs)
    assert curated.add_missing(conn, SAMPLE)["created"] == 2
    assert "Bœuf bourguignon" not in titles(conn)


def test_another_name_of_the_dish_counts(conn):
    services.create_dish(conn, title="Tarte flambée", description="Déjà là.", source="wikidata", qid="Q9")
    assert curated.add_missing(conn, SAMPLE)["created"] == 2
    assert "Flammekueche" not in titles(conn)


@pytest.mark.parametrize("status", ["hidden", "merged", "rejected"])
def test_a_dish_the_admin_removed_is_not_brought_back(conn, status):
    services.create_dish(conn, title="Œufs mimosa", description="Retiré.", source="user", status=status)
    assert curated.add_missing(conn, SAMPLE)["created"] == 2
    rows = conn.execute("SELECT status FROM dishes WHERE title_norm = ?", (title_norm("Œufs mimosa"),)).fetchall()
    assert [r["status"] for r in rows] == [status]


def test_the_whole_list_fits_a_catalogue(conn, dishes):
    before = len(titles(conn))
    summary = curated.add_missing(conn)
    assert summary["listed"] == len(ENTRIES) and summary["created"] + summary["existing"] == len(ENTRIES)
    assert summary["created"] >= len(ENTRIES) - len(dishes)
    assert len(titles(conn)) == before + summary["created"]
    slugs = [r["slug"] for r in conn.execute("SELECT slug FROM dishes")]
    assert len(slugs) == len(set(slugs))
    assert curated.add_missing(conn)["created"] == 0


# ---------------------------------------------------------------- migration 3

def test_migration_3_leaves_an_empty_catalogue_empty(tmp_path):
    path = tmp_path / "fresh.sqlite3"
    assert db.migrate(path) == 4
    conn = db.connect(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 0
    finally:
        conn.close()


def test_migration_3_adds_the_list_to_an_existing_catalogue_once(tmp_path):
    path = tmp_path / "live.sqlite3"
    db.migrate(path)
    conn = db.connect(path)
    try:
        # A catalogue as it was before this migration: schema 2, with dishes, one of them hidden.
        kept = services.create_dish(conn, title="Brie de Meaux", description="Fromage.", source="wikidata", qid="Q6")
        hidden_title = ENTRIES[0]["title"]
        services.create_dish(conn, title=hidden_title, description="Caché par l'admin.", source="wikidata",
                             status="hidden")
        conn.execute("PRAGMA user_version = 2")
        assert db.migrate(path) == 4
        assert conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 2 + len(ENTRIES) - 1
        assert conn.execute("SELECT title FROM dishes WHERE id = ?", (kept,)).fetchone()["title"] == "Brie de Meaux"
        same = conn.execute("SELECT status FROM dishes WHERE title_norm = ?", (title_norm(hidden_title),)).fetchall()
        assert [r["status"] for r in same] == ["hidden"]
        assert conn.execute("SELECT COUNT(*) FROM dishes WHERE source = 'manual' AND status = 'active'"
                            ).fetchone()[0] == len(ENTRIES) - 1
        assert db.migrate(path) == 4
        assert conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 2 + len(ENTRIES) - 1
    finally:
        conn.close()


def test_migration_3_is_all_or_nothing(tmp_path, monkeypatch):
    path = tmp_path / "live.sqlite3"
    db.migrate(path)
    conn = db.connect(path)
    try:
        services.create_dish(conn, title="Brie de Meaux", description="Fromage.", source="wikidata")
        conn.execute("PRAGMA user_version = 2")
        monkeypatch.setattr(curated, "load", lambda: SAMPLE + [{"title": "Sans description"}])
        with pytest.raises(KeyError):
            db.migrate(path)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert titles(conn) == ["Brie de Meaux"]
    finally:
        conn.close()


# ---------------------------------------------------------------- command line

def test_import_curated_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PLATS_DATA_DIR", str(tmp_path))
    assert cli.main(["import-curated"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first == {"listed": len(ENTRIES), "created": len(ENTRIES), "existing": 0}
    assert cli.main(["import-curated"]) == 0
    assert json.loads(capsys.readouterr().out) == {"listed": len(ENTRIES), "created": 0, "existing": len(ENTRIES)}
    conn = db.connect(tmp_path / "plats.sqlite3")
    try:
        assert conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == len(ENTRIES)
        assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'import_curated'").fetchone()[0] == 2
    finally:
        conn.close()


# ---------------------------------------------------------------- Wikidata import and hand-added dishes

def run_import(conn, tmp_path):
    client = importer.make_client(httpx.MockTransport(handler_factory([])))
    with client:
        return importer.run_import(conn, client=client, images_dir=tmp_path / "images", enrich=False, images=False)


def test_wikidata_import_gives_its_qid_to_a_hand_added_dish_of_the_same_name(conn, tmp_path):
    curated.add_missing(conn, [{"title": "Cassoulet", "description": "Haricots blancs mijotés avec confit et couennes."}])
    summary = run_import(conn, tmp_path)
    assert summary["created"] == 3  # quiche lorraine, ratatouille, brie de Meaux: not a second cassoulet
    rows = conn.execute("SELECT * FROM dishes WHERE title_norm = 'cassoulet'").fetchall()
    assert len(rows) == 1 and rows[0]["qid"] == "Q1" and rows[0]["source"] == "manual"
    assert rows[0]["description"].startswith("Haricots blancs") and rows[0]["wiki_url"].endswith("/Cassoulet")
    assert run_import(conn, tmp_path)["created"] == 0


def test_wikidata_import_leaves_a_curated_dish_with_a_qid_as_written(conn, tmp_path):
    curated.add_missing(conn, [{"title": "Cassoulet de Castelnaudary", "qid": "Q1",
                                "description": "Haricots blancs mijotés avec confit et couennes."}])
    assert run_import(conn, tmp_path)["created"] == 3
    row = conn.execute("SELECT * FROM dishes WHERE qid = 'Q1'").fetchone()
    assert row["title"] == "Cassoulet de Castelnaudary" and row["description"].startswith("Haricots blancs")


def test_wikidata_import_does_not_take_over_a_visitor_proposal(conn, tmp_path):
    services.create_dish(conn, title="Cassoulet", description="Proposé par un visiteur.", source="user")
    assert run_import(conn, tmp_path)["created"] == 4
    assert conn.execute("SELECT COUNT(*) FROM dishes WHERE title_norm = 'cassoulet'").fetchone()[0] == 2


@pytest.mark.parametrize("live_title, listed_title", [
    ("Cagouilles à la charentaise", "Escargots à la charentaise"),
    ("Choucroute de la mer", "Choucroute aux poissons"),
])
def test_a_listed_dish_already_live_under_its_other_name_is_not_added_twice(conn, live_title, listed_title):
    # pazka/hosh-management#108: these two are live under another name, without the list's QID.
    services.create_dish(conn, title=live_title, description="Déjà au catalogue sous ce nom.", source="wikidata")
    entry = next(e for e in ENTRIES if e["title"] == listed_title)
    assert curated.add_missing(conn, [entry]) == {"listed": 1, "created": 0, "existing": 1}
    assert titles(conn) == [live_title]
