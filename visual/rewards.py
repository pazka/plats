"""Visual harness only: fixed visitors one answer short of a reward, for the use case TESTING.md P3 (play page
right after the live answer that reaches 5 "Bien joué !", 25 "SUPER !" with the `neon` palette, and 30 with
the first badge "🥄 Commis de cuisine"). visual/shoot.mjs runs it inside the throwaway container after
visual/imports.py (`docker exec -i <ctr> python - < visual/rewards.py`).
One visitor per reward and per width (`r<n>-<width>`), since each shot answers once in the browser: n - 1
answers through the app's own vote path (signed token + services.record_vote) and a skip on every other
active dish but one, its own target, which no other visitor of this script answers. So the play page can only
offer that dish, the live answer (static/app.js, POST /api/vote) is the n-th, its result shows that dish's
answers (fixed by visual/answers.py), and the page then shows the end section: the same picture on every run.
Prints one JSON line: the signed visitor cookies. Never run against the live site."""
import json
import time

from app import db, security, services
from app.config import load_settings
from app.web import VISITOR_COOKIE

settings = load_settings()
conn = db.connect(str(settings.db_path))
ISSUED = int(time.time() * 1000) - 60_000  # past the think time, well inside the token TTL
REWARDS = [5, 25, 30]
WIDTHS = [1400, 1024, 390]  # visual/cases.mjs WIDTHS


def vote(visitor: str, dish_id: int, choice: str) -> None:
    token = security.issue_vote_token(settings.secret_key, dish_id, visitor, ISSUED)
    services.record_vote(conn, settings, visitor, token, choice, ip_hash="visual")


# the dishes without an image, by slug (the Aligot of imports.py has one: kept out, a skip for everybody)
dishes = [r["id"] for r in conn.execute(
    "SELECT id FROM dishes WHERE status = 'active' AND COALESCE(image_path, '') = '' ORDER BY slug").fetchall()]
visitors = [(n, w) for n in REWARDS for w in WIDTHS]
targets, rest = dishes[:len(visitors)], dishes[len(visitors):]
assert len(rest) >= max(REWARDS) - 1, (len(dishes), "not enough dishes for the largest reward")
active = [r["id"] for r in conn.execute("SELECT id FROM dishes WHERE status = 'active' ORDER BY id").fetchall()]

signer = security.VisitorSigner(settings.secret_key)
out = {"cookie": VISITOR_COOKIE}
for (n, w), target in zip(visitors, targets):
    visitor = f"visual-r{n:02d}-{w:04d}-000001"
    answered = rest[:n - 1]
    for dish_id in answered:
        vote(visitor, dish_id, "ragout")
    for dish_id in active:
        if dish_id != target and dish_id not in answered:
            vote(visitor, dish_id, "skip")
    assert services.answer_count(conn, visitor) == n - 1, visitor
    out[f"r{n}-{w}"] = signer.dumps(visitor)
print(json.dumps(out))
