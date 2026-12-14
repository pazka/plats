// Visual use cases covered by the harness (ids from TESTING.md "Visual use cases").
// Each: { id, path, dark?, mask?, fixText?, steps?, admin? }.
// - mask: CSS selectors made invisible before the shot (layout kept): content that is random or
//   depends on the date. Listed in TESTING.md next to the case.
// - fixText: { selector: text } replaced (and shown, `hidden` removed) before the shot (the random dish of the play page: its
//   length would move the layout, so the text is pinned and the rest of the page is compared).
// - steps(page, base): browser actions before the shot (clicks, typing), Node built-ins only.
// - visitor: "me" | "done", the shot is taken as that fixed visitor of visual/answers.py (signed cookie).
// - { seed: "answers.py" }: not a shot, a data step: runs visual/answers.py in the harness container. The
//   cases before it see the fresh seed (no answer); the cases after it see the same answers on every run.
//   A later seed step (imports.py) adds its visitors to those of the earlier ones.
// - admin: the shot is taken with the admin session that visual/run.sh creates (cookie on /admin).
//   Admin cases come last and only read, except M2 (3 failed logins, under the 5/15 min lockout), whose
//   audit lines are what M11 shows.
export const WIDTHS = [1400, 1024, 390];

const RANDOM_DISH = {
  "#dish-title": "Plat masqué",
  "#dish-desc": "Description masquée : le serveur choisit le plat au hasard.",
  "#dish-region": "Région",
};

// The play page greys its answer buttons for 650 ms after a dish is shown (MIN_THINK in static/app.js):
// shoot once they are enabled, as a player sees them, or the shot depends on how fast the page loaded.
async function thinkTimeOver(p) {
  if (!(await p.waitFor(`(() => { const b = [...document.querySelectorAll("button[name=choice]")];
    return b.length > 0 && b.every((x) => !x.disabled); })()`))) {
    throw new Error("the answer buttons never became enabled");
  }
}

export const CASES = [
  { id: "P1-play", path: "/", fixText: RANDOM_DISH, dark: true, steps: thinkTimeOver },
  { id: "B1-browse", path: "/plats" },
  { id: "B2-browse-page2", path: "/plats?page=2" },
  ...["az", "votes", "consensus", "dispute", "recent"].map((k) => ({ id: `B3-sort-${k}`, path: `/plats?tri=${k}` })),
  { id: "B4-search-hit", path: "/plats?q=GRATIN+DAUPHINOIS" },
  { id: "B5-search-none", path: "/plats?q=garbure" },
  { id: "D1-dish", path: "/plat/cassoulet" },
  { id: "D6-404", path: "/plat/nexiste-pas" },
  { id: "S1-stats-empty", path: "/stats", dark: true },
  { id: "F1-propose", path: "/proposer" },
  {
    id: "F3-propose-errors",
    path: "/proposer",
    // submit the empty form without the browser's own validation bubble (novalidate): server-side errors
    steps: async (p) => {
      await p.evaluate(`document.querySelector("#propose-submit").click(); true`);
      if (!(await p.waitFor(`!!document.querySelector(".alert") && document.readyState === "complete"`))) {
        throw new Error("no validation errors shown");
      }
    },
    mask: ["#pow-status"],
  },
  {
    id: "F2-propose-similar",
    path: "/proposer",
    // a name close to a seeded dish: the live list (GET /api/similaires) shows it
    steps: async (p) => {
      await p.evaluate(`(() => { const n = document.querySelector("#nom"); n.value = "Quiche lorainne";
        n.dispatchEvent(new Event("input", { bubbles: true })); return true; })()`);
      if (!(await p.waitFor(`!!document.querySelector("#similar-live .similar-title")`))) {
        throw new Error("no similar dish shown");
      }
    },
    mask: ["#pow-status"],
  },
  { id: "A1-about", path: "/a-propos" },
  { id: "M1-admin-login", path: "/admin/login" },
  {
    id: "M2-admin-login-error",
    path: "/admin/login",
    // wrong password and code: "Identifiants invalides." (one failed attempt per shot, 3 < lockout 5)
    steps: async (p) => {
      await p.evaluate(`(() => { document.querySelector("#password").value = "not-the-password";
        document.querySelector("#totp").value = "000000";
        document.querySelector("form button[type=submit]").click(); return true; })()`);
      if (!(await p.waitFor(`!!document.querySelector("p.alert") && document.readyState === "complete"`))) {
        throw new Error("no login error shown");
      }
    },
  },
  { id: "M3-admin-dashboard", path: "/admin", admin: true },
  { id: "M4-admin-dishes", path: "/admin/plats", admin: true },
  { id: "M4-admin-dishes-search", path: "/admin/plats?q=quiche", admin: true },
  { id: "M4-admin-dishes-none", path: "/admin/plats?q=garbure", admin: true },
  // "créé le <date>" sits in the line under the title: that whole line is masked
  { id: "M5-admin-dish-edit", path: "/admin/plats/2", admin: true, mask: ["h1 + p.muted"] },
  { id: "M6-admin-submissions", path: "/admin/propositions", admin: true },
  { id: "M7-admin-votes", path: "/admin/votes", admin: true },
  { id: "M8-admin-categories", path: "/admin/categories", admin: true },
  { id: "M9-admin-words", path: "/admin/mots", admin: true },
  { id: "M10-admin-settings", path: "/admin/reglages", admin: true },
  // the date of each line and the salted IP hash (a new salt per container) are masked
  {
    id: "M11-admin-journal", path: "/admin/journal", admin: true,
    mask: ["table.table tbody td:nth-child(1)", "table.table tbody td:nth-child(4)"],
  },
  // ---- after this step the catalogue has answers (visual/answers.py): the cases above must stay before it
  { seed: "answers.py" },
  // P2: the no-JS path after an answer (`POST /voter` redirects here): receipt, slip, 7 stamps; next dish random
  { id: "P2-play-after-answer", path: "/?apres=quiche-lorraine", visitor: "me", fixText: RANDOM_DISH, steps: thinkTimeOver },
  { id: "P4-play-no-question-left", path: "/", visitor: "done" },
  { id: "D2-dish-my-answer", path: "/plat/quiche-lorraine", visitor: "me" },
  { id: "D3-dish-consensus", path: "/plat/ratatouille" },
  // a merged dish answers 301 to its target: the shot is the target page
  {
    id: "D5-dish-merged", path: "/plat/specialite-test-34",
    steps: async (p) => {
      if ((await p.evaluate("location.pathname")) !== "/plat/specialite-test-33") throw new Error("no redirect to the target");
    },
  },
  // "Réponses par jour" depends on today's date: the bars and the date line are masked
  { id: "S2-stats-filled", path: "/stats", mask: ["ol.per-day", "ol.per-day + p.muted"], dark: true },
  // ---- after this step the catalogue also has a Wikidata dish with a licensed image (visual/imports.py: the
  // app's own importer fed by fixed answers) and the visitor "img" who skipped every other dish
  { seed: "imports.py" },
  // P5: the play page offering that dish: photo and credit at the top of the slate, no chalk fork and knife
  { id: "P5-play-dish-image", path: "/", visitor: "img", steps: thinkTimeOver },
  // D4: its dish page: figure with author and licence links, "Wikidata (CC0)" and the Wikipédia link
  { id: "D4-dish-wikidata-image", path: "/plat/aligot" },
  // ---- after this step fixed visitors stand one answer short of a reward, one per reward and width, each with
  // a single dish left to answer (visual/rewards.py). Their answers come after every case that shows counts.
  { seed: "rewards.py" },
  // P3: the live answer (static/app.js, POST /api/vote) that reaches the reward: milestone, loyalty card turned
  // to the next five numbers, palette and badge; then no dish is left, so the end section shows.
  ...[
    [5, "Bien joué !", "classique", ""],
    [25, "SUPER !", "neon", ""],
    [30, "GÉNIAL !", "neon", "🥄 Commis de cuisine"],
  ].map(([n, title, palette, badge]) => ({
    id: `P3-play-reward-${n}`,
    path: "/",
    visitor: (w) => `r${n}-${w}`,
    steps: (p) => answerToReward(p, n, title, palette, badge),
  })),
  // ---- the cases below write (a new dish, a refused answer): they stay last, after every read-only case
  // F4: a new dish, through the real form (proof of work solved by the page's own script, minimum fill
  // time waited). One dish per width, so the second width does not meet the first one as "similar".
  {
    id: "F4-propose-thanks",
    path: "/proposer",
    steps: async (p) => {
      await propose(p, await newDish(p));
      await merci(p, false);
    },
  },
  // F5: the same dish proposed again: the server shows it as similar, "Oui, c'est celui-là" -> merci, duplicate
  {
    id: "F5-propose-duplicate",
    path: "/proposer",
    steps: async (p) => {
      const name = await newDish(p);
      await propose(p, name);
      const same = `[...document.querySelectorAll(".similar li")].find((li) =>
        li.querySelector("strong")?.textContent === ${JSON.stringify(name)})?.querySelector('button[name="decision"]')`;
      if (!(await p.waitFor(`document.readyState === "complete" && !!(${same})`, 20000))) {
        throw new Error("the dish of F4 is not offered as similar");
      }
      await p.evaluate(`(${same}).click(); true`);
      await merci(p, true);
    },
  },
  // E1: the no-JS answer form past its per-visitor limit (rl_vote 3/3s): the 429 page of main.py. The
  // refused answers carry no valid token, so nothing is recorded; the limit is a 3 s window.
  {
    id: "E1-rate-limited",
    path: "/a-propos",
    steps: async (p) => {
      const limited = await p.evaluate(`(async () => {
        for (let i = 0; i < 10; i++) {
          const r = await fetch("/voter", { method: "POST", redirect: "manual", credentials: "same-origin",
            body: new URLSearchParams({ token: "visual", choice: "skip" }) });
          if (r.status === 429) {
            const f = document.createElement("form"); f.method = "post"; f.action = "/voter";
            document.body.appendChild(f); f.submit(); return true;
          }
        }
        return false;
      })()`);
      if (!limited) throw new Error("the answer form was never rate limited");
      if (!(await p.waitFor(`document.readyState === "complete" && location.pathname === "/voter"
        && document.body.textContent.includes("Doucement")`))) {
        throw new Error("no 429 page shown");
      }
    },
  },  // E1, second state: the propose form past its per-visitor limit (rl_submit 5/1h). A fresh visitor per width
  // proposes five new dishes through the real form (the page's own proof of work and minimum fill time), then a
  // sixth: the form comes back with its 429 error and the values typed. Per IP (rl_submit_ip 20/1h) that is
  // 3 (F4) + 3 x 5 = 18 accepted proposals, so every width meets the per-visitor limit, not the per-IP one.
  {
    id: "E1-propose-rate-limited",
    path: "/proposer",
    steps: async (p, base) => {
      const w = await p.evaluate("innerWidth");
      const names = LIMIT_DISHES[w];
      if (!names) throw new Error(`no dishes for width ${w}`);
      for (let i = 0; i < names.length; i++) {
        if (i > 0) await p.goto(base + "/proposer");
        const outcome = await proposeAnyway(p, names[i]);
        const want = i < names.length - 1 ? "merci" : "limited";
        if (outcome !== want) throw new Error(`proposal ${i + 1} of ${names.length}: ${outcome}, expected ${want}`);
      }
      if ((await p.evaluate(`document.querySelector("#nom").value`)) !== names[names.length - 1]) {
        throw new Error("the refused form lost the name typed");
      }
    },
    mask: ["#pow-status"],
  },
];

// E1 (propose): five accepted dishes then the refused sixth, per width (one fresh visitor each)
const LIMIT_DISHES = {
  1400: ["Bréjaude limousine", "Cousinat ardéchois", "Pistache gersoise", "Farcidure corrézienne", "Mique sarladaise", "Gâteau battu picard"],
  1024: ["Ficelle picarde", "Kig ha farz", "Potjevleesch flamand", "Pounti cantalou", "Tourteau fromager", "Gâteau battu picard"],
  390: ["Fiadone corse", "Baeckeoffe alsacien", "Garbure béarnaise", "Truffade auvergnate", "Waterzooi nordiste", "Gâteau battu picard"],
};

/** Sends the propose form with its own button; if the server lists similar dishes, answers "Non, c'est un
 * autre plat" (so the proposal still counts). Returns "merci", "limited" (the 429 error) or what it saw. */
async function proposeAnyway(p, name) {
  // the page that sent the form carries a mark, so only the server's answer (a new document) is read
  await p.evaluate("window.qaSent = true; true");
  await propose(p, name);
  const state = `(() => {
    if (window.qaSent || document.readyState !== "complete" || location.pathname !== "/proposer") return "";
    if (document.querySelector("h1")?.textContent.startsWith("Merci")) return "merci";
    const alert = document.querySelector(".alert");
    if (alert) return alert.textContent.includes("beaucoup de plats récemment") ? "limited" : "error: " + alert.textContent.trim();
    if (document.querySelector('.similar button[value="different"]')) return "similar";
    return "";
  })()`;
  for (let round = 0; round < 2; round++) {
    if (!(await p.waitFor(`!!${state}`, 20000))) return "no answer";
    const seen = await p.evaluate(state);
    if (seen !== "similar") return seen;
    await p.evaluate(`window.qaSent = true; document.querySelector('.similar button[value="different"]').click(); true`);
  }
  return "similar twice";
}

/** P3: answers the only dish left with the first category, as a player clicks it, and waits for the reward.
 * The milestone hides itself after 1.6 s (2.6 s for "SUPER !"): the harness drops the page's timers of 1.5 s
 * or more before the click, so the shot shows it however slow the machine is (the page code is unchanged). */
async function answerToReward(p, n, title, palette, badge) {
  await thinkTimeOver(p);
  await p.evaluate(`(() => {
    const st = window.setTimeout.bind(window);
    window.setTimeout = (f, ms, ...a) => (ms >= 1500 ? 0 : st(f, ms, ...a));
    document.querySelector("button[name=choice]:not([value=skip])").click();
    return true;
  })()`);
  const ok = `(() => {
    const m = document.getElementById("milestone");
    return !!m && !m.hidden && document.getElementById("milestone-title").textContent === ${JSON.stringify(title)}
      && !document.getElementById("end").hidden && document.getElementById("count").textContent === "${n}"
      && document.documentElement.getAttribute("data-palette") === ${JSON.stringify(palette)}
      && document.getElementById("badge").textContent === ${JSON.stringify(badge)};
  })()`;
  if (!(await p.waitFor(ok))) {
    const seen = await p.evaluate(`[document.getElementById("milestone-title").textContent,
      document.getElementById("count").textContent, document.documentElement.getAttribute("data-palette"),
      document.getElementById("badge").textContent, document.getElementById("end").hidden].join(" | ")`);
    throw new Error(`no reward ${n} shown (${seen})`);
  }
}

// F4/F5: one new dish per width (no shared word with each other or with the seed, see the F5 check)
const NEW_DISHES = { 1400: "Matafan savoyard", 1024: "Pachade auvergnate", 390: "Fouace aveyronnaise" };

async function newDish(p) {
  const w = await p.evaluate("innerWidth");
  if (!NEW_DISHES[w]) throw new Error(`no new dish for width ${w}`);
  return NEW_DISHES[w];
}

/** Fills the propose form and sends it with its own button (the page solves the proof of work). */
async function propose(p, name) {
  await p.evaluate(`(() => {
    const set = (sel, v) => { const e = document.querySelector(sel); e.value = v; e.dispatchEvent(new Event("input", { bubbles: true })); };
    set("#nom", ${JSON.stringify(name)});
    set("#description", "Une galette épaisse cuite à la poêle, servie chaude en parts, sucrée ou salée.");
    set("#region", "France");
    document.querySelector("#propose-submit").click();
    return true;
  })()`);
}

/** Waits for merci.html and checks its branch (duplicate or new dish). */
async function merci(p, duplicate) {
  if (!(await p.waitFor(`document.readyState === "complete" && location.pathname === "/proposer"
    && document.querySelector("h1")?.textContent.startsWith("Merci")`, 20000))) {
    throw new Error("no thank-you page");
  }
  if ((await p.evaluate(`document.body.textContent.includes("pas de doublon")`)) !== duplicate) {
    throw new Error(duplicate ? "thank-you page without its duplicate line" : "a new dish taken as a duplicate");
  }
}
