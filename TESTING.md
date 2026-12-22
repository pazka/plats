# Testing

The suite is the safety net for upgrades (Python, FastAPI/Starlette, argon2-cffi, pyotp, base image,
Actions): a Dependabot PR is mergeable on a green `ci` run alone.

## Run it

In the image's base family, so nothing runs on the host:

```bash
for v in 3.12 3.13 3.14 3.15; do
  docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/app:ro -w /app -v plats_venv$v:/venv \
    python:$v-slim-trixie sh -c "[ -x /venv/bin/python ] || python -m venv /venv;
      /venv/bin/pip install -q -r requirements-dev.txt && /venv/bin/python -m pytest -p no:cacheprovider"
done
```

(Windows Git Bash: prefix with `MSYS_NO_PATHCONV=1`, mount `"$(cygpath -w "$PWD")"`.)

Image on the next Python before Dependabot proposes it:

```bash
sed 's/python:3.15-slim-trixie/python:3.16-slim-trixie/g' Dockerfile | docker build -f - -t plats:next .
```

then run the `Container smoke test` step of `ci.yml` against `plats:next`.

## CI (`.github/workflows/ci.yml`)

PRs, `main` and `agent/**` branches. `test (python 3.12|3.13|3.14|3.15)` runs pytest inside
`python:<v>-slim-trixie`. `image`: JS syntax check, build, Trivy CRITICAL gate, hardened container smoke
(`scripts/smoke.py`, uid 10001, read-only rootfs), browser e2e. Only `main` pushes to ghcr.

## What is covered

Existing suites: admin auth (argon2id + TOTP, replay, lockout, CSRF, session expiry), votes and tokens,
proposer anti-abuse, rate limits, selection, text/moderation, export (no formula cells), importer against
recorded Wikidata/frwiki fixtures (no network), security headers and **no external resources in pages**,
migrations 1→4.

`tests/test_upgrade.py` adds:
- every admin route (GET and POST) → 303 to `/admin/login` without a session;
- every public route → pinned status + content type; `/api/question` payload shape;
- fresh-DB schema snapshot (`tests/fixtures/schema.json`), `user_version` 4, WAL, foreign keys,
  idempotent migrate;
- an admin hash made before the upgrade still verifies (else the owner is locked out); new hashes argon2id;
- TOTP with a fixed secret and time gives the same code, accepted once.

`tests/test_curated.py` covers the hand-picked dishes (`app/curated_dishes.json`):
- the list itself: fields, lengths, no two entries for one dish (name, other names, QID, slug);
- `curated.add_missing`: creates active dishes marked as hand-written, twice changes nothing, skips a dish already
  there under the same name (accents, plural, article), under another listed name or under the same QID, and never
  brings back a hidden, merged or rejected dish;
- migration 3: an empty catalogue stays empty (so every test and the e2e seed keep their own dishes), an existing
  one gets the list once, and a failing list leaves the database at version 2 with nothing added;
- `python -m app.cli import-curated` (output, idempotence, audit line);
- the Wikidata import next to hand-added dishes: same name → the dish gets the QID and keeps its text; a curated
  dish with a QID is left as written; a visitor's proposal is not taken over.

`tests/test_retired.py` covers the dishes taken out of the game (`app/retired_dishes.json`, local cheeses):
- the list itself: fields, no entry twice, none of the famous cheeses, no hand-picked dish;
- `retired.hide_listed`: hides an active dish of the Wikidata import by QID or by its live slug, keeps its answers,
  tells two dishes of the same name apart, twice changes nothing, never touches a dish added by hand or proposed by
  a visitor, nor one that is not active; a hidden dish answers 404 and leaves the list and the `/healthz` count;
- migration 4: hides the listed dishes once and writes one admin-journal line, a dish the admin activates again
  stays active, an empty catalogue gets nothing, a failing list leaves the database at version 3 untouched;
- the Wikidata import: a listed dish is not created (by QID, or by name for an entry without QID); an item that only
  shares the name of an entry with a QID is created; a listed dish the admin put back is updated as usual.

Regenerate the schema snapshot only together with a new migration:
`UPDATE_SCHEMA_SNAPSHOT=1 python -m pytest tests/test_upgrade.py`.

The look (2026-12-06, bistro redesign) is pinned where it carries a rule: `tests/test_misc.py` checks that the
stylesheet loads nothing from outside (`url()` = data URI or a `.woff2` under `/static/fonts/`, served with
its OFL licence), that public pages do not load the category colours and that the result names no category
class or emoji (a colour would steer the answer like an emoji would), the five numbered stamps of the loyalty
card across a milestone, and the server-rendered receipt rows and slip of the no-JS path. `e2e/browser.cjs`
checks in a browser: the font really loads, answer lines have no background and one ink, the pen loop
surrounds the chosen label, receipt row and bar, stamps (none for a skip, card turned at 5), the slip on a
phone with the whole question in one screen, no animation at all under `prefers-reduced-motion`.
Added after the first QA round of that redesign (each of these fails on the code it was written against):
- no word of a dish name is cut on the slate: 18 real long names at 1400, 1280, 1024, 900, 390 and 320 px, and
  without JS at 1400, 1024, 900 and 390 px (the title is sized on its longest word: `--fit`, measured by
  `app.js`, default in `style.css`);
- a visitor who comes back with a late `app.js` (150 ms): `--hue` takes at most two values during the load
  of `/`, `/plats` and `/stats` (the colour is animated for the step of a new answer only);
- the pen is put away once its loop has faded, and turning a phone (or narrowing a window) after or during
  the loop leaves no horizontal scroll;
- "1 réponse" / "2 réponses" as written by the script;
- palettes `or` and `cosmique` (theme, milestone stamp, what flies) and a dish with a photo (no fork and
  knife drawn over it, name still whole). These need 50 and 200 answers and a photo the seed does not have:
  the test rewrites the reply of `/api/vote` on its way to the page (palette, milestone, image of the next
  dish); the page code that handles it is the real one. 162 checks in all.

`tests/test_logging.py` pins the logging standard (hosh-management AGENTS.md §11): the `startup` and
`shutdown` lines (fields, no secret value), one `error` line with `err` {type, message, stack} and the route
template (never the raw path) on an unhandled exception, which requests are logged at info+ (5xx, admin 4xx,
slow, with a slow route) and which stay at debug, `X-Request-Id` echoed or generated, `LOG_LEVEL=debug`,
security events, the importer job lines (`import_start`, `import_done` with `dur_ms` and counts,
`import_failed`). `tests/test_monitor_logs.py` pins the e2e log gate `scripts/monitor_logs.py`
(new and old line formats, `err` as a dict, `--fail-on-error` exit codes, `--ignore`).

## Deliberately not covered

- Live Wikidata/Wikimedia (`wikidata-live.yml`, manual dispatch only).
- Real `set-admin.sh` (interactive, owner-only).

## Upgrades checked

- **Python 3.12 → 3.14** (2026-10-19): 178/178 tests on 3.12.15, 3.13.16, 3.14.8; image rebuilt on
  `python:3.14-slim-trixie` healthy, uid 10001, `scripts/smoke.py` all checks passed → go.
- **Python 3.14 → 3.15** (2026-11-23, supersedes Dependabot #11): 191/191 tests on 3.15.2 (`python:3.15-slim-trixie`)
  with the unchanged `requirements-dev.txt` pins (every compiled package has a 3.15 wheel: argon2-cffi-bindings,
  cffi, pydantic-core, RapidFuzz, MarkupSafe); no new warning against 3.14. The image, Trivy gate, hardened
  smoke, browser e2e and visual regression are proven by `ci` on the PR. The matrix keeps 3.12–3.14.
- Known upcoming break: Starlette warns that `TestClient` over `httpx` is deprecated (`httpx2`). When a
  Starlette bump removes it, the test client import is what fails, not the app.

## Visual use cases

Owned by the QA agent (hosh-management `AGENTS.md` §3). Every page and every state a visitor or the
admin can reach. Each one is shot at **desktop 1400, laptop 1024 and phone 390** wide (full page), and in
light mode, plus dark mode where marked. Data: a fresh container seeded with `e2e/seed.py` (45 dishes, no
votes, default categories), `PLATS_POW_DIFFICULTY=12`, outbound HTTP to a dead proxy. Live-site checks after a
deploy use only the read-only cases marked **live**.

Determinism the harness must provide, because a diff should only mean a real change: the server picks the
next dish at random (`services.next_question`), so the harness answers the same fixed sequence of dishes by
slug and masks the dish card where it cannot. `/stats` "par jour" depends on today's date, so mask that
block. Turn animations off (`prefers-reduced-motion: reduce`, already honoured by `style.css`).

| # | Use case | Steps to reach it | Notes |
|---|---|---|---|
| P1 | Play: first question | `GET /` with a fresh visitor cookie | slate with the dish, menu lines with dotted leaders and `kbd` hints (both hidden on touch), skip, empty loyalty card; **live**; dark |
| P2 | Play: after an answer | P1, click a category (also the no-JS `POST /voter` path) | `?apres=<slug>`: receipt "L'addition" ("x % ont répondu comme toi" + one row per category chosen), one stamp on the loyalty card, next dish; under 900 px the short slip "x % comme toi" on the slate and the receipt below the menu |
| P3 | Play: reward reached | answer 5 dishes (`SMALL` milestone "Bien joué !"), 25 ("SUPER !", palette `neon`), 30 (first badge "🥄 Commis de cuisine"; 45 seeded dishes are enough), see `app/rewards.py` | rubber stamp rendered by `static/app.js`, loyalty card turned to the next five numbers; animations off |
| P4 | Play: no question left | visitor who has answered or skipped every active dish (or an empty catalogue) | `#end` section shown, dish card hidden |
| P5 | Play: dish with an image and credit | dish with `image`, `image_author` and licence set (admin edit) | `figure` + `figcaption` at the top of the slate; the chalk fork and knife is not drawn (it would sit on the photo) |
| B1 | Browse: list A→Z | `GET /plats` | count line, chips with top category, pagination (45 dishes > 1 page); **live** |
| B2 | Browse: page 2 | `GET /plats?page=2` | "← Précédent" link |
| B3 | Browse: each sort | `GET /plats?tri=<key>` for every key of `services.SORTS` | keys `az`, `votes`, `consensus`, `dispute`, `recent`; note in the count line for `consensus`/`dispute` |
| B4 | Browse: search hit | `GET /plats?q=GRATIN+DAUPHINOIS` | "pour « … »" |
| B5 | Browse: no result | `GET /plats?q=garbure` | empty-list message |
| D1 | Dish page, no answer yet | `GET /plat/cassoulet` | 0 réponse, no consensus line; **live** (any active slug) |
| D2 | Dish page, answered by me | P2 on that dish, then `GET /plat/<slug>` | my row highlighted "(votre réponse)", skips line |
| D3 | Dish page, ≥ 3 answers | three visitors answer the same dish | consensus label |
| D4 | Dish page with image + Wikipédia link | Wikidata-sourced dish (importer fixture) | source line "Wikidata (CC0)" |
| D5 | Merged dish | admin merges A into B, `GET /plat/<A>` | 301 to B (shot = B) |
| D6 | 404 | `GET /plat/nexiste-pas` | `error.html` |
| S1 | Stats, empty | `GET /stats` on the fresh seed | "Pas encore assez de réponses" ×2, "Pas encore de réponses"; **live** (filled); dark |
| S2 | Stats, filled | after a few answers by several visitors | coverage bars, leaderboard, consensual/contested, per day (masked) |
| F1 | Propose: empty form | `GET /proposer` | **live** |
| F2 | Propose: similar dishes found | type a name close to an existing dish (e.g. "Quiche lorainne") | similar list, submit button hidden |
| F3 | Propose: validation errors | submit empty / too short | `.alert` with the messages |
| F4 | Propose: thank you | valid new dish, proof of work solved | `merci.html`, normal branch |
| F5 | Propose: duplicate | propose the same pending dish again | `merci.html`, `duplicate` branch |
| A1 | About | `GET /a-propos` | contact; **live** |
| N1 | Nav on phone | any page at 390 | header nav wraps, `aria-current` on the active entry |
| E1 | Rate limited | exceed the rate limit on the no-JS `POST /voter` form or on `POST /proposer` | 429 page "Doucement ! …" (`main.py`), proposer form with its 429 error |
| M1 | Admin login | `GET /admin/login` | password + TOTP fields; never on the live site |
| M2 | Admin login error | wrong password or code | error message, lockout counter |
| M3 | Dashboard | log in (`e2e/run.sh` creates a throwaway admin) | counters, import status (offline import failure shown cleanly) |
| M4 | Dishes list, filters, search | `/admin/plats`, `?source=user`, `?q=garbure` | bulk actions, merge form |
| M5 | Dish edit | `/admin/plats/<id>` | form with image fields |
| M6 | Submissions | `/admin/propositions` (after F4) | accept / reject / merge |
| M7 | Votes | `/admin/votes`, `?categorie=tarte` | table + delete form |
| M8 | Categories | `/admin/categories` | list + add form |
| M9 | Words (moderation) | `/admin/mots` | lists + forms |
| M10 | Settings | `/admin/reglages` | toggles |
| M11 | Audit log | `/admin/journal` | entries from the session |

Status (2026-12-11): **covered**. The harness `visual/` covers P1–P5, B1–B5, D1–D6, S1, S2, F1–F5, A1,
E1 (the `POST /voter` 429 page and the propose form with its 429 error), M1–M11 (and N1 through every 390 px shot):
46 cases, 144 pictures.
E1's second state is the last case: a fresh visitor per width proposes five new dishes through the real form
(the page's own proof of work and minimum fill time; "Non, c'est un autre plat" if the server lists similar
dishes), then a sixth, which `rl_submit` (5/1h per visitor) refuses: the form comes back with its 429 error and
the values typed. Per IP that is 3 (F4) + 3 × 5 = 18 accepted proposals, under `rl_submit_ip` (20/1h).
P3 comes after P5 and D4: `visual/rewards.py` (a third `{ seed }` step) leaves fixed visitors one answer short of
5, 25 and 30 (one per reward and width, `r<n>-<width>`), each with a single dish left (a skip on every other one),
through the app's own vote path. The case clicks the first category as a player does: the live `POST /api/vote`
answer of `static/app.js` reaches the reward ("Bien joué !"; "SUPER !" with the `neon` palette; "GÉNIAL !" with
the badge "🥄 Commis de cuisine"), the loyalty card turns to the next five numbers and the end section shows. The
milestone hides itself after 1.6 s (2.6 s): the case drops the page's timers of 1.5 s or more before its click, so
the shot never depends on the machine's speed; the page code is unchanged.
P5 and D4 come after the answered cases: `visual/imports.py` (a second `{ seed }` step) runs the app's own importer
(`importer.run_import`, images on) on one fixed Wikidata answer ("Aligot", `Q900001`, a licensed PNG drawn by the
script) through an `httpx.MockTransport`, so nothing leaves the container; then the fixed visitor "img" skips every
other active dish, so its play page (P5) can only offer the Aligot. D4 is `/plat/aligot`.
The writing cases come after every read-only case: F4 proposes one new dish per width through the real form
(the page's own proof of work and minimum fill time), F5 proposes the same name again and picks "Oui, c'est
celui-là" on the server's similar list, E1 sends refused answers (no valid token, nothing recorded) until the
3 s per-visitor limit answers 429, then shoots the 429 page.
The answered cases come last: after the read-only cases of the fresh seed, `visual/shoot.mjs` runs
`visual/answers.py` in the throwaway container (`cases.mjs` `{ seed }` step). It answers through the app's own
vote path (signed token + `services.record_vote`) as fixed visitors ("me": 7 answers and 1 skip; "done": skipped
every dish; 4 others), merges "Spécialité test 34" into "33" with `services.merge_dishes`, and prints the signed
cookies of "me" and "done" for the cases that set `visitor`. P2's next dish is random, so its text is pinned as in P1;
S2 masks "Réponses par jour" (today's date).
Admin cases use one session made in `visual/run.sh` by the app's own `auth.create_session` (a TOTP login
per shot would hit the replay guard); M2 makes 3 failed logins (lockout at 5), which are the lines M11 shows.

How it works:
- `visual/run.sh IMAGE` starts the built image hardened (read-only, no caps, uid 10001, outbound HTTP to a
  dead proxy), seeds it with `e2e/seed.py`, then `node visual/shoot.mjs` drives the runner's Chrome over the
  DevTools protocol (Node built-ins only, no package). Each case is shot full page at 1400 / 1024 / 390 wide
  (viewport height 900, dark where marked), animations and transitions off. 1400 and 1024 are shot in a
  Chrome with a mouse (`hover: hover`, so the play page's key hints show), 390 in a touch Chrome without one.
  Every shot waits for `document.fonts.ready`: the display face (Abril Fatface, `app/static/fonts/`) is a
  web font and the fallback face must never be compared.
- Masks (`visual/cases.mjs`): P1's dish title, description and region are replaced by fixed text and the
  region is always shown (the server picks the dish at random); F2 and F3 hide `#pow-status`; M5 hides the
  line under the title (creation date); M11 hides the date and the salted IP hash of each line.
- The app's CSP (`style-src 'self'`) refuses an injected `<style>`, so the harness lifts it for its own pages
  (`Page.setBypassCSP`); a shot fails if the freeze/mask style is not in effect. Before 2026-12-07 it was
  silently refused (masks and freeze did not apply); the 57 earlier baselines came out identical with it. S1 is the empty
  seed, so its "par jour" block has no date in it. Below 900 px the page background of a full-page shot
  stops: that is the screenshot method, not the page.
- Comparison in Chrome (canvas): a pixel differs when a channel moves by more than 24; a case fails when
  more than 0.1 % of its pixels differ, when the page size changes, on a page error, or when a baseline has
  no case any more. CI (`image` job, step "Visual regression") uploads `visual-<sha>`: every shot, a red
  diff picture per difference and `report.json`.
- Baselines in `visual/baseline/`, made by the CI runner's Chrome (fonts differ elsewhere, so a local run
  against them shows font differences; `visual/baseline/chrome.txt` names the Chrome). A wanted visual
  change: the PR says so, takes the new shots from the `visual-<sha>` artifact into `visual/baseline/`, and
  QA compares before and after. A new Chrome on the runner that moves pixels is a QA baseline PR of its own.
  CI runs it with `VISUAL_PRINT_NEW=1`: every failing shot is also printed in the job log (chunked base64 +
  sha256), and `node visual/from-log.mjs <job log> [dir]` writes them back, for an agent whose sandbox
  cannot download Actions artifacts. Look at each picture before committing it.
- Local: `docker build -t plats:local . && visual/run.sh plats:local` (needs node ≥ 22 and Chrome,
  `CHROME=/path`); `visual/run.sh plats:local --update` rewrites the baselines (QA only).
