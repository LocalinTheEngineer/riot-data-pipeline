// Apex Meta Tracker frontend. Plain ES modules, no build step.
// Data comes from the FastAPI backend under /api.
import { drawMetaMap } from "./metamap.js";

const state = {
  patches: [],          // empty = all
  roles: [],            // empty = all
  tier: null,           // null = all players
  minGames: 30,
  meta: null,           // filter options from /api/meta
};

const $ = (sel, root = document) => root.querySelector(sel);
const fmt = new Intl.NumberFormat("en-GB");
const pct = (n) => `${n.toFixed(1)}%`;

async function api(path, params = {}) {
  const url = new URL(path, location.origin);
  for (const [key, value] of Object.entries(params)) {
    for (const v of [].concat(value)) if (v !== null && v !== undefined) url.searchParams.append(key, v);
  }
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${(await res.json().catch(() => ({}))).detail ?? res.statusText}`);
  return res.json();
}

const filterParams = () => ({ patch: state.patches, role: state.roles, tier: state.tier });

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  node.append(...children.filter(Boolean));
  return node;
}

function icon(champ, size = 40) {
  return champ.icon
    ? el("img", { src: champ.icon, alt: "", width: size, height: size, loading: "lazy" })
    : el("span", { class: "noicon", "aria-hidden": "true" });
}

// ---------------------------------------------------------------- intro
async function renderIntro() {
  const s = await api("/api/summary");
  const updated = s.last_run
    ? new Date(s.last_run).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : "never";
  $("#headline").textContent = "Who's actually winning at the top of the TR ladder";
  $("#standfirst").innerHTML =
    `<strong>${fmt.format(s.matches)}</strong> ranked games from <strong>${fmt.format(s.players)}</strong> ` +
    `Challenger, Grandmaster and Master players, covering <strong>${s.champions}</strong> champions. ` +
    `Last updated ${updated}.`;
}

// -------------------------------------------------------------- filters
function chipGroup(container, options, isOn, onToggle) {
  container.replaceChildren(
    ...options.map(({ value, label }) =>
      el("button", {
        type: "button", class: "chip", "aria-pressed": String(isOn(value)),
        text: label, onclick: () => onToggle(value),
      }),
    ),
  );
}

function renderFilters() {
  const m = state.meta;
  const toggle = (list, v) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  chipGroup($("#f-patch"), [{ value: null, label: "All" }, ...m.patches.slice(0, 4).map((p) => ({ value: p, label: p }))],
    (v) => (v === null ? state.patches.length === 0 : state.patches.includes(v)),
    (v) => { state.patches = v === null ? [] : toggle(state.patches, v); update(); });

  chipGroup($("#f-role"), [{ value: null, label: "All" }, ...m.roles.map((r) => ({ value: r.id, label: r.label }))],
    (v) => (v === null ? state.roles.length === 0 : state.roles.includes(v)),
    (v) => { state.roles = v === null ? [] : toggle(state.roles, v); update(); });

  chipGroup($("#f-tier"), [{ value: null, label: "All" }, ...m.tiers.map((t) => ({ value: t, label: t }))],
    (v) => state.tier === v,
    (v) => { state.tier = v; update(); });
}

function wireMinGames() {
  const input = $("#f-min");
  const out = $("#f-min-out");
  let timer;
  input.addEventListener("input", () => {
    out.textContent = input.value;
    clearTimeout(timer);
    timer = setTimeout(() => { state.minGames = Number(input.value); update(); }, 200);
  });
}

// ---------------------------------------------------------------- hero
let heroChamp = null;

function setHero(champ) {
  const pick = $("#hero-pick");
  if (!champ) { pick.hidden = true; return; }
  pick.hidden = false;
  pick.replaceChildren(
    champ.icon ? el("img", { src: champ.icon, alt: "", width: 48, height: 48 }) : "",
    el("span", {},
      el("b", { text: `${champ.name} is winning the most right now` }),
      `${pct(champ.win_rate)} win rate across ${fmt.format(champ.games)} games with these filters.`),
  );

  if (heroChamp === champ.id) return;
  heroChamp = champ.id;
  const art = $("#hero-art");
  art.classList.remove("is-loaded");
  if (!champ.splash) return;
  const img = new Image();
  img.onload = () => {
    if (heroChamp !== champ.id) return;     // filters changed while loading
    art.style.setProperty("--splash", `url("${champ.splash}")`);
    art.classList.add("is-loaded");
  };
  img.src = champ.splash;
}

// ---------------------------------------------------------- meta view
function tugBar(winRate) {
  // +-15 percentage points around 50% fills half the bar.
  const span = Math.min(Math.abs(winRate - 50) / 15, 1) * 50;
  return el("div", { class: "tug", role: "img", "aria-label": `${pct(winRate)} win rate` },
    el("i", { class: winRate >= 50 ? "win" : "loss", style: `width:${span}%` }));
}

function magnitudeBar(value, max, label) {
  return el("div", { class: "bar", role: "img", "aria-label": label },
    el("i", { style: `width:${(value / max) * 100}%` }));
}

function rankingList(rows, { value, bar }) {
  return el("ol", { class: "champ-list" },
    ...rows.map((c, i) =>
      el("li", { class: "champ-row" },
        el("span", { class: "rank", text: String(i + 1) }),
        icon(c),
        el("span", { class: "who" }, el("b", { text: c.name }), el("span", { text: `${fmt.format(c.games)} games` })),
        bar(c),
        el("span", { class: "value", text: value(c) }),
      ),
    ),
  );
}

async function renderMeta(view) {
  const data = await api("/api/champions", { ...filterParams(), min_games: state.minGames });
  const champs = data.champions;
  if (!champs.length) {
    setHero(null);
    view.replaceChildren(el("p", { class: "empty", text:
      "No champion has that many games with these filters. Lower the minimum games or widen the filters." }));
    return;
  }

  const strongest = [...champs].sort((a, b) => b.win_rate - a.win_rate).slice(0, 10);
  const weakest = [...champs].sort((a, b) => a.win_rate - b.win_rate).slice(0, 10);
  const popular = [...champs].sort((a, b) => b.pick_rate - a.pick_rate).slice(0, 10);
  const maxPick = popular[0].pick_rate;
  setHero(strongest[0]);

  const section = (title, note, rows, opts) =>
    el("section", { class: "ranking" }, el("h2", { text: title }), el("p", { class: "note", text: note }), rankingList(rows, opts));

  const winOpts = { value: (c) => pct(c.win_rate), bar: (c) => tugBar(c.win_rate) };

  const mapBox = el("div", { class: "metamap" });
  const controls = el("div", { class: "map-controls" });
  const mapSection = el("section", { class: "map-section" },
    el("div", { class: "map-head" },
      el("div", {},
        el("h2", { text: "Meta map" }),
        el("p", { class: "note", text:
          "Every champion with enough games, placed by how often it's picked and how often it wins. " +
          "Blue rings win more than they lose, coral rings lose more. Hover a portrait for numbers; " +
          "hold Ctrl and scroll, or use the buttons, to zoom." })),
      controls),
    mapBox);

  view.replaceChildren(
    mapSection,
    el("div", { class: "rankings" },
      section("Strongest right now", `Highest win rate among champions with at least ${state.minGames} games.`, strongest, winOpts),
      section("Struggling", `Lowest win rate among champions with at least ${state.minGames} games.`, weakest, winOpts),
      section("Most played", `Share of matches where the champion was picked.`, popular,
        { value: (c) => pct(c.pick_rate), bar: (c) => magnitudeBar(c.pick_rate, maxPick, `${pct(c.pick_rate)} pick rate`) }),
    ),
  );

  const map = drawMetaMap(mapBox, champs);
  controls.replaceChildren(
    el("button", { type: "button", class: "chip", text: "Zoom in", onclick: map.zoomIn }),
    el("button", { type: "button", class: "chip", text: "Zoom out", onclick: map.zoomOut }),
    el("button", { type: "button", class: "chip", text: "Reset", onclick: map.reset }),
  );
}

// --------------------------------------------------------------- router
const routes = { meta: renderMeta };

function currentRoute() {
  const [, name = "meta"] = location.hash.match(/^#\/?([^/]*)/) ?? [];
  return routes[name] ? name : "meta";
}

async function update() {
  renderFilters();
  const view = $("#view");
  const route = currentRoute();
  document.querySelectorAll("[data-route]").forEach((a) => {
    if (a.dataset.route === route) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  try {
    await routes[route](view);
  } catch (err) {
    view.replaceChildren(el("p", { class: "error", text: `Couldn't load data: ${err.message}. Is the database running? Try: docker compose up -d` }));
  }
}

async function start() {
  try {
    state.meta = await api("/api/meta");
  } catch (err) {
    $("#standfirst").textContent = `Couldn't reach the API (${err.message}). Start it with: python -m uvicorn api.main:app`;
    return;
  }
  wireMinGames();
  window.addEventListener("hashchange", update);
  renderIntro().catch(() => {});
  update();
}

start();
