// Meta map: pick rate (x) vs win rate (y), one champion portrait per point.
// Uses D3 (vendored in web/vendor) for scales, axes and zoom.
/* global d3 */

const MARGIN = { top: 24, right: 24, bottom: 48, left: 56 };
const ICON = 30;

export function drawMetaMap(container, champs, { onPick } = {}) {
  container.replaceChildren();
  const width = container.clientWidth || 900;
  const height = Math.max(420, Math.min(620, width * 0.62));
  const innerW = width - MARGIN.left - MARGIN.right;
  const innerH = height - MARGIN.top - MARGIN.bottom;

  // sqrt scale: pick rates are skewed (a few very popular champions), this spreads the crowd.
  const x0 = d3.scaleSqrt().domain([0, d3.max(champs, (d) => d.pick_rate) * 1.08]).range([0, innerW]);
  const [lo, hi] = d3.extent(champs, (d) => d.win_rate);
  const pad = 2;
  const y0 = d3.scaleLinear()
    .domain([Math.min(lo, 50) - pad, Math.max(hi, 50) + pad])
    .range([innerH, 0]);
  const avgPick = d3.mean(champs, (d) => d.pick_rate);

  const svg = d3.select(container).append("svg")
    .attr("viewBox", `0 0 ${width} ${height}`)
    .attr("class", "metamap-svg")
    .attr("role", "img")
    .attr("aria-label", `Meta map of ${champs.length} champions: pick rate against win rate. The ranked lists below show the same data.`);

  const defs = svg.append("defs");
  defs.append("clipPath").attr("id", "plot-clip")
    .append("rect").attr("width", innerW).attr("height", innerH);
  defs.append("clipPath").attr("id", "icon-clip").attr("clipPathUnits", "objectBoundingBox")
    .append("rect").attr("width", 1).attr("height", 1).attr("rx", 0.22);

  const g = svg.append("g").attr("transform", `translate(${MARGIN.left},${MARGIN.top})`);
  const gx = g.append("g").attr("class", "axis").attr("transform", `translate(0,${innerH})`);
  const gGrid = g.append("g").attr("class", "grid");
  const gy = g.append("g").attr("class", "axis");

  g.append("text").attr("class", "axis-title").attr("x", innerW).attr("y", innerH + 40)
    .attr("text-anchor", "end").text("Pick rate (share of matches, %)");
  g.append("text").attr("class", "axis-title").attr("transform", "rotate(-90)")
    .attr("x", 0).attr("y", -42).attr("text-anchor", "end").text("Win rate %");

  const plot = g.append("g").attr("clip-path", "url(#plot-clip)");

  // Quadrant names, pinned to the corners of the plot.
  const corners = [
    { text: "Popular and winning", x: innerW - 8, y: 18, anchor: "end" },
    { text: "Strong but rarely picked", x: 8, y: 18, anchor: "start" },
    { text: "Popular but losing", x: innerW - 8, y: innerH - 10, anchor: "end" },
    { text: "Off-meta", x: 8, y: innerH - 10, anchor: "start" },
  ];
  g.append("g").selectAll("text").data(corners).join("text")
    .attr("class", "quadrant").attr("x", (d) => d.x).attr("y", (d) => d.y)
    .attr("text-anchor", (d) => d.anchor).text((d) => d.text);

  const evenLine = plot.append("line").attr("class", "guide");
  const avgLine = plot.append("line").attr("class", "guide");
  const evenLabel = plot.append("text").attr("class", "guide-label").text("50% win rate");
  const avgLabel = plot.append("text").attr("class", "guide-label").text("average pick rate");

  // Draw least-picked first so popular champions sit on top.
  const nodes = plot.append("g").selectAll("g.champ")
    .data([...champs].sort((a, b) => a.pick_rate - b.pick_rate), (d) => d.id)
    .join("g")
    .attr("class", (d) => `champ ${d.win_rate >= 50 ? "is-win" : "is-loss"}`)
    .attr("tabindex", 0)
    .attr("role", "img")
    .attr("aria-label", (d) => `${d.name}: ${d.win_rate.toFixed(1)}% win rate, ${d.pick_rate.toFixed(1)}% pick rate, ${d.games} games`);

  nodes.append("rect").attr("class", "ring")
    .attr("x", -ICON / 2 - 2).attr("y", -ICON / 2 - 2)
    .attr("width", ICON + 4).attr("height", ICON + 4).attr("rx", 8);
  nodes.each(function (d) {
    const node = d3.select(this);
    if (d.icon) {
      node.append("image").attr("href", d.icon)
        .attr("x", -ICON / 2).attr("y", -ICON / 2).attr("width", ICON).attr("height", ICON)
        .attr("clip-path", "url(#icon-clip)");
    } else {
      node.append("rect").attr("class", "noicon-dot")
        .attr("x", -ICON / 2).attr("y", -ICON / 2).attr("width", ICON).attr("height", ICON).attr("rx", 6);
    }
  });

  // Tooltip
  const tip = d3.select(container).append("div").attr("class", "map-tip").attr("hidden", "");
  const fmt = d3.format(".1f");
  const show = (event, d) => {
    tip.attr("hidden", null).html(
      `<b>${d.name}</b><span>${fmt(d.win_rate)}% win rate</span>` +
      `<span>${fmt(d.pick_rate)}% pick rate</span><span>${d3.format(",")(d.games)} games</span>`);
    const box = container.getBoundingClientRect();
    const node = event.currentTarget.getBoundingClientRect();
    const left = Math.min(node.right - box.left + 8, box.width - 190);
    tip.style("left", `${left}px`).style("top", `${node.top - box.top - 4}px`);
    d3.select(event.currentTarget).raise();
  };
  const hide = () => tip.attr("hidden", "");
  nodes.on("pointerenter", show).on("focus", show).on("pointerleave", hide).on("blur", hide)
    .on("click", (event, d) => onPick?.(d))
    .on("keydown", (event, d) => { if (event.key === "Enter") onPick?.(d); });

  function render(x, y) {
    gx.call(d3.axisBottom(x).ticks(Math.max(3, Math.min(8, innerW / 120))).tickSizeOuter(0));
    gy.call(d3.axisLeft(y).ticks(6).tickSizeOuter(0));
    gGrid.call(d3.axisLeft(y).ticks(6).tickSize(-innerW).tickFormat(""));
    evenLine.attr("x1", 0).attr("x2", innerW).attr("y1", y(50)).attr("y2", y(50));
    avgLine.attr("x1", x(avgPick)).attr("x2", x(avgPick)).attr("y1", 0).attr("y2", innerH);
    evenLabel.attr("x", 6).attr("y", y(50) - 6);
    avgLabel.attr("x", x(avgPick) + 6).attr("y", innerH - 28);
    nodes.attr("transform", (d) => `translate(${x(d.pick_rate)},${y(d.win_rate)})`);
  }

  const zoom = d3.zoom().scaleExtent([1, 8])
    .translateExtent([[0, 0], [innerW, innerH]]).extent([[0, 0], [innerW, innerH]])
    // Mouse wheel zooms only with Ctrl held (or a trackpad pinch), so the page still scrolls.
    .filter((event) => (event.type !== "wheel" || event.ctrlKey || event.metaKey) && !event.button)
    .on("zoom", ({ transform }) => render(transform.rescaleX(x0), transform.rescaleY(y0)));
  svg.call(zoom).on("dblclick.zoom", null);

  render(x0, y0);
  const animate = (fn) => svg.transition().duration(250).call(fn);
  return {
    zoomIn: () => animate((t) => zoom.scaleBy(t, 1.6)),
    zoomOut: () => animate((t) => zoom.scaleBy(t, 1 / 1.6)),
    reset: () => animate((t) => zoom.transform(t, d3.zoomIdentity)),
  };
}
