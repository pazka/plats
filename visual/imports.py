"""Visual harness only: one Wikidata-sourced dish with a licensed image, for the use cases TESTING.md P5
(play page with an image and its credit) and D4 (dish page with image, "Wikidata (CC0)" and the Wikipédia
link). visual/shoot.mjs runs it inside the throwaway container after visual/answers.py
(`docker exec -i <ctr> python - < visual/imports.py`).
The dish goes through the app's own importer (importer.run_import, images on), fed by an
httpx.MockTransport with fixed answers as in tests/test_importer.py: nothing leaves the container. The
image is a fixed PNG drawn here (standard library), so the shot is the same on every run. Then the fixed
visitor "img" skips every other active dish, so its play page can only show this one.
Prints one JSON line: the signed visitor cookie of "img". Never run against the live site."""
import json
import struct
import time
import zlib

import httpx

from app import db, importer, security, services
from app.config import load_settings
from app.web import VISITOR_COOKIE

importer._sleep = lambda s: None  # no pause between the (fake) Wikimedia calls

settings = load_settings()
conn = db.connect(str(settings.db_path))
ISSUED = int(time.time() * 1000) - 60_000  # past the think time, well inside the token TTL
IMG = "visual-img-000000000001"
QID = "Q900001"
TITLE = "Aligot"

assert conn.execute("SELECT COUNT(*) FROM dishes WHERE qid = ?", (QID,)).fetchone()[0] == 0, "run once"


def png(w: int = 480, h: int = 320) -> bytes:
    """A fixed picture: warm diagonal bands, a darker plate in the middle."""
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            band = ((x + y) // 40) % 2
            r, g, b = (236, 200, 120) if band else (222, 176, 96)
            if (x - w / 2) ** 2 / 150 ** 2 + (y - h / 2) ** 2 / 100 ** 2 <= 1:
                r, g, b = (250, 244, 228)
            rows += bytes((r, g, b))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


SPARQL = {"head": {"vars": ["item", "label", "desc", "img", "article"]}, "results": {"bindings": [{
    "item": {"type": "uri", "value": f"http://www.wikidata.org/entity/{QID}"},
    "label": {"type": "literal", "xml:lang": "fr", "value": "aligot"},
    "desc": {"type": "literal", "xml:lang": "fr",
             "value": "purée de pommes de terre filée à la tome fraîche, spécialité de l'Aubrac"},
    "img": {"type": "uri", "value": "http://commons.wikimedia.org/wiki/Special:FilePath/Aligot.png"},
    "article": {"type": "uri", "value": "https://fr.wikipedia.org/wiki/Aligot"},
}]}}
NO_DRINKS = {"head": {"vars": ["item"]}, "results": {"bindings": []}}
COMMONS = {"query": {"pages": {"1": {"imageinfo": [{
    "thumburl": "https://upload.wikimedia.org/thumb/Aligot.png", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Aligot.png",
    "extmetadata": {"Artist": {"value": "<a href='//commons.wikimedia.org/wiki/User:Exemple'>Jeanne Exemple</a>"},
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}}]}}}}


def handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "query.wikidata.org":
        return httpx.Response(200, json=NO_DRINKS if "Q40050" in request.url.params["query"] else SPARQL)
    if host == "commons.wikimedia.org":
        return httpx.Response(200, json=COMMONS)
    if host == "upload.wikimedia.org":
        return httpx.Response(200, content=png(), headers={"content-type": "image/png"})
    return httpx.Response(404, json={})


with importer.make_client(httpx.MockTransport(handler)) as client:
    summary = importer.run_import(conn, client=client, images_dir=settings.images_dir, enrich=False, images=True)
assert summary["created"] == 1 and summary["images"] == 1, summary
row = conn.execute("SELECT id, slug, source, image_path, wiki_url FROM dishes WHERE qid = ?", (QID,)).fetchone()
assert (row["slug"], row["source"], row["image_path"]) == ("aligot", "wikidata", f"{QID}.png"), dict(row)

# P5: "img" skips every other active dish, so the play page can only offer the Aligot
for other in conn.execute("SELECT id FROM dishes WHERE status = 'active' AND id != ? ORDER BY id",
                          (row["id"],)).fetchall():
    token = security.issue_vote_token(settings.secret_key, other["id"], IMG, ISSUED)
    services.record_vote(conn, settings, IMG, token, "skip", ip_hash="visual")

print(json.dumps({"cookie": VISITOR_COOKIE, "img": security.VisitorSigner(settings.secret_key).dumps(IMG)}))
