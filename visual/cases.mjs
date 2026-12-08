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
// - admin: the shot is taken with the admin session that visual/run.sh creates (cookie on /admin).
//   Admin cases come last and only read, except M2 (3 failed logins, under the 5/15 min lockout), whose
//   audit lines are what M11 shows.
export const WIDTHS = [1400, 1024, 390];

const RANDOM_DISH = {
  "#dish-title": "Plat masqué",
  "#dish-desc": "Description masquée : le serveur choisit le plat au hasard.",
  "#dish-region": "Région",
};

export const CASES = [
  { id: "P1-play", path: "/", fixText: RANDOM_DISH, dark: true },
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
  { id: "P2-play-after-answer", path: "/?apres=quiche-lorraine", visitor: "me", fixText: RANDOM_DISH },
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
];
