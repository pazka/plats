# plats

**plats.hosh.it** — a social experiment: which category (Pain, Purée, Soupe, Sandwich, Tarte,
Gratin, Ragoût, Salade, Saucisse, Ingrédient) is a French dish closest to? One question at a time, colourful
thanks for every answer, public statistics per dish.

- Product spec: [`BRIEF.md`](BRIEF.md)
- Builder/agent instructions: [`CLAUDE.md`](CLAUDE.md)
- Dish data: [Wikidata](https://www.wikidata.org) (CC0), which is mostly cheeses and protected products, plus a
  hand-picked list of cooked dishes, [`app/curated_dishes.json`](app/curated_dishes.json) (descriptions written for
  this project; added to an existing catalogue by migration 3, to an empty one by `python -m app.cli import-curated`).
  The local cheeses of the Wikidata import that are not widely known are out of the game:
  [`app/retired_dishes.json`](app/retired_dishes.json) (hidden by migration 4, no longer created by the import).

## Stack

Python 3.15 · FastAPI · Jinja2 · SQLite (WAL, FTS5) · vanilla JS/CSS — one container, no CDN,
no external fonts, no analytics.

Look: a bistro table. A paper placemat on a gingham tablecloth, the dish chalked on a slate, the answers as
the lines of a menu (no colour, no emoji: neither may steer the answer), the result printed as a till
receipt, progress as a loyalty card stamped once per answer. The tablecloth changes colour with every
answer (`--hue`, animated for that step only, set at once when a page loads). A dish name is written as
large as its longest word allows, so no word is cut. One display face, Abril Fatface (SIL OFL 1.1, © TypeTogether), is served from
`app/static/fonts/` with its licence; everything else uses system fonts. Category colours are an
admin-only marker now (`/categories.css` is loaded by the admin pages only).

## Develop

```sh
python3.14 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest                       # test suite (no network needed)
PLATS_DATA_DIR=./data PLATS_COOKIE_SECURE=0 .venv/bin/uvicorn --factory app.main:run --reload
.venv/bin/python scripts/import_wikidata.py      # optional: load the Wikidata catalogue
.venv/bin/python -m app.cli import-curated       # optional: add the hand-picked dishes (no network)
```

Admin credentials for local use: `PLATS_LOCAL=1 scripts/set-admin.sh ./.env` then export the
values (or use `--env-file` with uvicorn).

## Deploy

See [`DEPLOY.md`](DEPLOY.md) (env vars, volume, health URL, first-run commands, smoke checks,
and the decisions taken where the brief was silent). CI: `.github/workflows/ci.yml`
(tests → build → Trivy CRITICAL gate → `ghcr.io/pazka/plats:ci` + `:<sha>`) and
`release.yml` (tag `v*` → `:vX.Y.Z` + `:latest`).
