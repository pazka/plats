"""Visual harness only: answers by fixed visitors, so the "answered" use cases (TESTING.md P2, P4, D2,
D3, D5, S2) have the same data on every run. visual/shoot.mjs runs it inside the throwaway container
(`docker exec -i <ctr> python - < visual/answers.py`) after the cases of the fresh seed were shot.
Every vote goes through the app's own path (signed vote token + services.record_vote), the merge through
services.merge_dishes. Prints one JSON line: the signed visitor cookies of "me" and "done".
Never run against the live site."""
import json
import time

from app import db, security, services
from app.config import load_settings
from app.web import VISITOR_COOKIE

settings = load_settings()
conn = db.connect(str(settings.db_path))
ISSUED = int(time.time() * 1000) - 60_000  # past the think time, well inside the token TTL

ME = "visual-me-000000000001"
DONE = "visual-done-0000000001"
OTHERS = [f"visual-other-00000000{i}" for i in range(1, 5)]


def dish(title: str):
    row = conn.execute("SELECT id, slug FROM dishes WHERE title = ? AND status = 'active'", (title,)).fetchone()
    assert row, title
    return row


def vote(visitor: str, title: str, choice: str) -> None:
    d = dish(title)
    token = security.issue_vote_token(settings.secret_key, d["id"], visitor, ISSUED)
    services.record_vote(conn, settings, visitor, token, choice, ip_hash="visual")


assert conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 0, "answers.py expects the fresh seed"

# "me": 7 answers (loyalty card 5 -> 10, two stamps) and one skip
for title, cat in [("Quiche lorraine", "tarte"), ("Ratatouille", "ragout"), ("Croque-monsieur", "sandwich"),
                   ("Gratin dauphinois", "gratin"), ("Soupe à l'oignon", "soupe"), ("Salade niçoise", "salade"),
                   ("Hachis parmentier", "gratin")]:
    vote(ME, title, cat)
vote(ME, "Brie de Meaux", "skip")

# D3: Ratatouille has 5 answers (4 x ragoût); Pot-au-feu is contested; Quiche lorraine stays at 2 (D2)
for visitor, cat in zip(OTHERS, ["ragout", "ragout", "puree", "ragout"]):
    vote(visitor, "Ratatouille", cat)
for visitor, cat in zip(OTHERS, ["soupe", "ragout", "soupe", "ragout"]):
    vote(visitor, "Pot-au-feu", cat)
vote(OTHERS[0], "Quiche lorraine", "tarte")
for visitor, cat in zip(OTHERS[:3], ["gratin", "gratin", "gratin"]):
    vote(visitor, "Gratin dauphinois", cat)

# D5: "Spécialité test 34" (one answer) merged into "Spécialité test 33"
vote(OTHERS[1], "Spécialité test 34", "ingredient")
src, dst = dish("Spécialité test 34"), dish("Spécialité test 33")
assert (src["slug"], dst["slug"]) == ("specialite-test-34", "specialite-test-33"), (src["slug"], dst["slug"])
services.merge_dishes(conn, src["id"], dst["id"])

# P4: "done" skipped every active dish
for row in conn.execute("SELECT title FROM dishes WHERE status = 'active' ORDER BY id").fetchall():
    vote(DONE, row["title"], "skip")

signer = security.VisitorSigner(settings.secret_key)
print(json.dumps({"cookie": VISITOR_COOKIE, "me": signer.dumps(ME), "done": signer.dumps(DONE)}))
