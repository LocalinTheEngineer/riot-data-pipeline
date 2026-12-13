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
const games = (n) => `${fmt.format(n)} ${n === 1 ? "game" : "games"}`;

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
let summary = null;

async function renderIntro() {
  summary ??= await api("/api/summary");
  const s = summary;
  const updated = s.last_run
    ? new Date(s.last_run).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : "never";
  $("#headline").textContent = "Who's actually winning at the top of the TR ladder";
  $("#standfirst").innerHTML =
    `<strong>${fmt.format(s.matches)}</strong> ranked games from <strong>${fmt.format(s.players)}</strong> ` +
    `Challenger, Grandmaster and Master players, covering <strong>${s.champions}</strong> champions. ` +
    `Last updated ${updated}.`;
}

const champLink = (c) => `#/champion/${encodeURIComponent(c.id)}`;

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

function setSplash(champ) {
  const id = champ?.id ?? null;
  if (heroChamp === id) return;
  heroChamp = id;
  const art = $("#hero-art");
  art.classList.remove("is-loaded");
  if (!champ?.splash) return;
  const img = new Image();
  img.onload = () => {
    if (heroChamp !== id) return;     // the page or filters changed while loading
    art.style.setProperty("--splash", `url("${champ.splash}")`);
    art.classList.add("is-loaded");
  };
  img.src = champ.splash;
}

function setHeroPick(champ) {
  const pick = $("#hero-pick");
  if (!champ) { pick.hidden = true; return; }
  pick.hidden = false;
  pick.replaceChildren(
    champ.icon ? el("img", { src: champ.icon, alt: "", width: 48, height: 48 }) : "",
    el("span", {},
      el("a", { href: champLink(champ), class: "hero-pick-link" },
        el("b", { text: `${champ.name} is winning the most right now` })),
      `${pct(champ.win_rate)} win rate across ${fmt.format(champ.games)} games with these filters.`),
  );
}

function setHero(champ) {
  setSplash(champ);
  setHeroPick(champ);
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
        el("span", { class: "who" },
          el("a", { href: champLink(c), class: "row-link" }, el("b", { text: c.name })),
          el("span", { text: games(c.games) })),
        bar(c),
        el("span", { class: "value", text: value(c) }),
      ),
    ),
  );
}

// Win rate change between two patches: hollow dot = before, filled dot = after.
const DUMBBELL = [35, 65];
const onScale = (wr) => ((Math.min(Math.max(wr, DUMBBELL[0]), DUMBBELL[1]) - DUMBBELL[0]) / (DUMBBELL[1] - DUMBBELL[0])) * 100;

function dumbbell(c) {
  const a = onScale(c.win_rate_before);
  const b = onScale(c.win_rate_after);
  return el("div", {
    class: `dumbbell ${c.delta >= 0 ? "up" : "down"}`, role: "img",
    "aria-label": `Win rate ${pct(c.win_rate_before)} before, ${pct(c.win_rate_after)} now`,
  },
    el("span", { class: "span", style: `left:${Math.min(a, b)}%;width:${Math.abs(b - a)}%` }),
    el("span", { class: "dot before", style: `left:${a}%` }),
    el("span", { class: "dot after", style: `left:${b}%` }));
}

function moverList(rows) {
  return el("ul", { class: "champ-list" },
    ...rows.map((c) =>
      el("li", { class: "champ-row mover" },
        icon(c),
        el("span", { class: "who" },
          el("a", { href: champLink(c), class: "row-link" }, el("b", { text: c.name })),
          el("span", { text: `${pct(c.win_rate_before)} → ${pct(c.win_rate_after)}, ${fmt.format(c.games_before)} → ${fmt.format(c.games_after)} games` })),
        dumbbell(c),
        el("span", { class: `value delta ${c.delta >= 0 ? "up" : "down"}`,
          text: `${c.delta >= 0 ? "▲" : "▼"} ${Math.abs(c.delta).toFixed(1)}` }),
      ),
    ),
  );
}

function moversSection(m, minGames) {
  const head = el("div", { class: "section-head" });
  if (!m.before) {
    head.append(el("h2", { text: "Patch changes" }),
      el("p", { class: "note", text: "Rising and falling champions appear once there are games from two patches." }));
    return el("section", { class: "movers" }, head);
  }
  head.append(
    el("h2", { text: `What changed in patch ${m.after}` }),
    el("p", { class: "note", text:
      `Win rate now compared with patch ${m.before}, for the ${m.compared} champions with at least ${minGames} games in both. ` +
      `Swings of a few points on small samples are mostly noise. The patch filter doesn't apply here.` }));
  const col = (title, rows, empty) =>
    el("div", { class: "ranking" }, el("h3", { text: title }),
      rows.length ? moverList(rows) : el("p", { class: "empty", text: empty }));
  return el("section", { class: "movers" }, head,
    el("div", { class: "rankings" },
      col("Rising", m.rising, "No champion gained win rate with enough games in both patches."),
      col("Falling", m.falling, "No champion lost win rate with enough games in both patches.")));
}

async function renderMeta(view) {
  await renderIntro();
  const moverMin = Math.max(10, Math.round(state.minGames / 2));
  const [data, movers] = await Promise.all([
    api("/api/champions", { ...filterParams(), min_games: state.minGames }),
    api("/api/movers", { role: state.roles, tier: state.tier, min_games: moverMin }),
  ]);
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
    moversSection(movers, moverMin),
    el("div", { class: "rankings" },
      section("Strongest right now", `Highest win rate among champions with at least ${state.minGames} games.`, strongest, winOpts),
      section("Struggling", `Lowest win rate among champions with at least ${state.minGames} games.`, weakest, winOpts),
      section("Most played", `Share of matches where the champion was picked.`, popular,
        { value: (c) => pct(c.pick_rate), bar: (c) => magnitudeBar(c.pick_rate, maxPick, `${pct(c.pick_rate)} pick rate`) }),
    ),
  );

  const map = drawMetaMap(mapBox, champs, { onPick: (c) => { location.hash = champLink(c); } });
  controls.replaceChildren(
    el("button", { type: "button", class: "chip", text: "Zoom in", onclick: map.zoomIn }),
    el("button", { type: "button", class: "chip", text: "Zoom out", onclick: map.zoomOut }),
    el("button", { type: "button", class: "chip", text: "Reset", onclick: map.reset }),
  );
}

// -------------------------------------------------------- champion page
function breakdown(title, note, rows, label) {
  const maxGames = Math.max(...rows.map((r) => r.games));
  return el("section", { class: "breakdown" },
    el("h2", { text: title }),
    el("p", { class: "note", text: note }),
    el("ul", { class: "champ-list" },
      ...rows.map((r) =>
        el("li", { class: "breakdown-row" },
          el("span", { class: "who" }, el("b", { text: label(r) }),
            el("span", { text: games(r.games) })),
          el("div", { class: "games-bar", role: "img", "aria-label": games(r.games) },
            el("i", { style: `width:${(r.games / maxGames) * 100}%` })),
          tugBar(r.win_rate),
          el("span", { class: "value", text: pct(r.win_rate) }),
        ))));
}

async function renderChampion(view, id) {
  let d;
  try {
    d = await api(`/api/champions/${encodeURIComponent(id)}`, filterParams());
  } catch (err) {
    setHero(null);
    $("#headline").textContent = id;
    $("#standfirst").textContent = "";
    view.replaceChildren(
      el("a", { href: "#/", class: "back", text: "Back to the meta" }),
      el("p", { class: "empty", text: `No games for this champion with the current filters. Set the filters to All to see everything.` }));
    return;
  }

  setSplash(d);
  setHeroPick(null);
  $("#headline").textContent = d.name;
  $("#standfirst").innerHTML =
    `<strong>${pct(d.win_rate)}</strong> win rate and <strong>${pct(d.pick_rate)}</strong> pick rate ` +
    `across <strong>${fmt.format(d.games)}</strong> games with the current filters.`;

  const stat = (label, value) => el("div", {}, el("dt", { text: label }), el("dd", { text: value }));
  const num = (n, digits = 1) => (n === null || n === undefined ? "n/a" : n.toFixed(digits));

  view.replaceChildren(
    el("a", { href: "#/", class: "back", text: "Back to the meta" }),
    el("dl", { class: "statline" },
      stat("Win rate", pct(d.win_rate)),
      stat("Pick rate", pct(d.pick_rate)),
      stat("KDA", num(d.kda, 2)),
      stat("Kills / deaths / assists", `${num(d.kills)} / ${num(d.deaths)} / ${num(d.assists)}`),
      stat("CS per minute", num(d.cs_min)),
      stat("Damage to champions", fmt.format(Math.round(d.damage))),
      stat("Gold", fmt.format(Math.round(d.gold))),
      stat("Vision score", num(d.vision)),
    ),
    el("div", { class: "rankings" },
      breakdown("By role", "Where this champion is played, and how it does in each role.", d.roles, (r) => r.label),
      breakdown("By game length", "A rising win rate toward longer games means it scales into the late game.",
        d.by_length, (r) => r.label),
      breakdown("By patch", "Newest first. Small game counts swing a lot.", d.by_patch, (r) => `Patch ${r.patch}`),
    ),
  );
}

// -------------------------------------------------------- pipeline page
const STATUS = {
  success: { icon: "✓", label: "Success" },
  failed: { icon: "✕", label: "Failed" },
  running: { icon: "●", label: "Running" },
  interrupted: { icon: "!", label: "Interrupted" },
};
const when = (iso) => new Date(iso).toLocaleString("en-GB",
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function dailyChart(container, rows) {
  container.replaceChildren();
  if (!rows.length) return;
  const width = container.clientWidth || 800;
  const height = 220;
  const m = { top: 12, right: 8, bottom: 28, left: 44 };
  // Cap bar width so a few days of data don't turn into slabs.
  const right = Math.min(width - m.right, m.left + rows.length * 56);
  const x = d3.scaleBand().domain(rows.map((r) => r.day)).range([m.left, right]).padding(0.25);
  const y = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.matches)]).nice().range([height - m.bottom, m.top]);
  const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${width} ${height}`)
    .attr("class", "daily-svg").attr("role", "img")
    .attr("aria-label", "Matches collected per day; the run history table below has the details.");
  svg.append("g").attr("class", "grid").attr("transform", `translate(${m.left},0)`)
    .call(d3.axisLeft(y).ticks(4).tickSize(-(width - m.left - m.right)).tickFormat(""));
  svg.append("g").attr("class", "axis").attr("transform", `translate(${m.left},0)`)
    .call(d3.axisLeft(y).ticks(4).tickFormat(d3.format(",")).tickSizeOuter(0));
  const every = Math.ceil(rows.length / 10);
  svg.append("g").attr("class", "axis").attr("transform", `translate(0,${height - m.bottom})`)
    .call(d3.axisBottom(x).tickSizeOuter(0)
      .tickValues(rows.map((r) => r.day).filter((d, i) => i % every === 0))
      .tickFormat((d) => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short" })));
  const r = Math.min(4, x.bandwidth() / 2);
  svg.append("g").selectAll("path").data(rows).join("path")
    .attr("class", "day-bar")
    .attr("d", (d) => {
      const x0 = x(d.day), w = x.bandwidth(), y0 = y(d.matches), y1 = y(0), h = y1 - y0;
      const rr = Math.min(r, h);
      return `M${x0},${y1}V${y0 + rr}Q${x0},${y0} ${x0 + rr},${y0}H${x0 + w - rr}Q${x0 + w},${y0} ${x0 + w},${y0 + rr}V${y1}Z`;
    })
    .append("title").text((d) => `${new Date(d.day).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}: ${fmt.format(d.matches)} matches`);
}

async function renderPipeline(view) {
  const p = await api("/api/pipeline");
  setHero(null);
  $("#headline").textContent = "Pipeline health";
  const last = p.runs.find((r) => r.state === "success");
  $("#standfirst").innerHTML = p.runs.length
    ? `The collector has logged <strong>${p.runs.length}</strong> runs. ` +
      `<strong>${fmt.format(p.matches_7d)}</strong> new matches arrived in the last 7 days` +
      (last ? `, most recently on ${when(last.finished_at)}.` : ".")
    : "The collector hasn't run yet. Start it with: python -m src.pipeline";

  const stat = (label, value, help) => el("div", {}, el("dt", { text: label }), el("dd", { text: value }),
    help ? el("p", { class: "stat-help", text: help }) : "");
  const chartBox = el("div", { class: "daily" });

  view.replaceChildren(
    el("dl", { class: "statline" },
      stat("Success rate", p.success_rate === null ? "n/a" : `${Math.round(p.success_rate)}%`, "Last 30 runs"),
      stat("Average run time", p.avg_minutes === null ? "n/a" : `${Math.round(p.avg_minutes)} min`, "Successful runs"),
      stat("Matches, last 7 days", fmt.format(p.matches_7d)),
      stat("Problem runs", String(p.problem_runs), "Failed or interrupted, last 30 runs"),
    ),
    el("section", { class: "breakdown" },
      el("h2", { text: "Matches collected per day" }),
      el("p", { class: "note", text: "Each run downloads at most 1,500 new matches, so busy days queue up for the next run." }),
      chartBox),
    el("section", { class: "breakdown runs" },
      el("h2", { text: "Run history" }),
      el("p", { class: "note", text: "A run still marked running after 3 hours was cut off, usually because the PC slept or the window was closed." }),
      el("div", { class: "table-wrap" },
        el("table", { class: "runs-table" },
          el("thead", {}, el("tr", {},
            ...["Run", "Status", "Started", "Duration", "New matches", "Error"].map((h) =>
              el("th", { scope: "col", text: h, class: h === "New matches" ? "num" : "" })))),
          el("tbody", {},
            ...p.runs.map((r) => el("tr", {},
              el("td", { text: String(r.id) }),
              el("td", {}, el("span", { class: `status ${r.state}` },
                el("span", { "aria-hidden": "true", text: STATUS[r.state].icon }), STATUS[r.state].label)),
              el("td", { text: when(r.started_at) }),
              el("td", { text: r.minutes === null ? "" : `${Math.round(r.minutes)} min` }),
              el("td", { class: "num", text: fmt.format(r.matches_fetched ?? 0) }),
              el("td", { class: "err", text: r.error ?? "" }),
            )))))),
  );
  dailyChart(chartBox, p.daily);
}

// --------------------------------------------------------------- router
const routes = { meta: renderMeta, champion: renderChampion, pipeline: renderPipeline };

function currentRoute() {
  const [, name = "", arg = ""] = location.hash.match(/^#\/?([^/]*)\/?(.*)$/) ?? [];
  return routes[name] ? { name, arg: decodeURIComponent(arg) } : { name: "meta", arg: "" };
}

let lastRoute = "";

async function update() {
  renderFilters();
  const view = $("#view");
  const route = currentRoute();
  document.querySelectorAll("[data-route]").forEach((a) => {
    if (a.dataset.route === route.name) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  $("#filters").hidden = route.name === "pipeline";
  const key = `${route.name}/${route.arg}`;
  if (key !== lastRoute) { lastRoute = key; window.scrollTo(0, 0); }
  try {
    await routes[route.name](view, route.arg);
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
  update();
}

start();
