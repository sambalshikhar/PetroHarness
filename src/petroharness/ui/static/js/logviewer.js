// The log viewer: the interval's logs (or the whole well's), one layer on its own, or several layers one under the
// other to compare. The page uses it beside the conversation (compact), in the Well logs tab and full screen.
//
//   const v = new LogView({compact: true, onpick: ids => ...});
//   slot.appendChild(v.el);  v.open(runId, {layers: ["L3"]});          // then v.show(["L3", "L7"]), v.show([])
//
// v.el keeps its state while the page draws itself again: v.leaving() before it is taken out, v.back() once it is in. A view is a list of panels that share the tracks:
// each a window on depth, on the whole extent or on one layer. Its data: /api/run/<id>/logview (what there is to show)
// and /logdata (the curves of a window, at the detail the window needs).
// It uses the page's helpers: api, esc, toast, fmtN, fmtV, niceStep, fitText, cap, zoneKind, zoneWords, zoneLabel.

// ---------- how a lithology looks: its colour and pattern, as the server gives them (Petrophys's: ui/logstyle.py) ----------
const LOOKS = {};
const takeLooks = liths => Object.assign(LOOKS, liths || {});
const lookOf = name => LOOKS[name] || LOOKS[String(name || "").toUpperCase()] || {color: "#dcdcd8", pattern: ""};
const lithColor = name => lookOf(name).color;
function lithName(name) {                             // "CROSSBEDDED SAND" -> "Crossbedded sand"; a name in mixed case as it is
  const s = String(name || "unknown").replace(/_/g, " ");
  return /[a-z]/.test(s) ? s : cap(s.toLowerCase()).replace(/\bvcl\b/, "VCL");
}
const isMixed = z => !!z.shares && Object.keys(z.shares).length > 1;
const isThin = z => !!z.shares && !isMixed(z);
// a pattern's mark on a 16 × 12 tile, by the pattern's name in Petrophys; a name not listed here is drawn plain
const MARKS = (() => {
  const line = (c, ...p) => { c.beginPath(); c.moveTo(p[0], p[1]); for (let i = 2; i < p.length; i += 2) c.lineTo(p[i], p[i + 1]); c.stroke(); };
  const dot = (c, x, y, r = 0.9) => { c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); };
  const dash = c => { line(c, 1, 3, 6, 3); line(c, 9, 9, 14, 9); };
  const blocks = c => { line(c, 0, 0.5, 16, 0.5); line(c, 0, 6.5, 16, 6.5); line(c, 4, 0, 4, 6); line(c, 12, 6, 12, 12); };
  const slash = c => { line(c, 2, 11, 7, 1); line(c, 10, 11, 15, 1); };
  const cross = c => { line(c, 4, 1, 4, 7); line(c, 1, 4, 7, 4); line(c, 12, 6, 12, 12); line(c, 9, 9, 15, 9); };
  const vee = c => { line(c, 1, 2, 4, 6, 7, 2); line(c, 9, 7, 12, 11, 15, 7); };
  const tri = c => { c.beginPath(); c.moveTo(4, 1); c.lineTo(7, 6); c.lineTo(1, 6); c.fill(); c.beginPath(); c.moveTo(12, 6); c.lineTo(15, 11); c.lineTo(9, 11); c.fill(); };
  const ring = (c, x, y, r = 2.2) => { c.beginPath(); c.arc(x, y, r, 0, 7); c.stroke(); };
  const box = (c, x, y, s = 4) => c.strokeRect(x, y, s, s);
  const star = (c, x, y) => { line(c, x - 2, y, x + 2, y); line(c, x, y - 2, x, y + 2); line(c, x - 1.5, y - 1.5, x + 1.5, y + 1.5); line(c, x - 1.5, y + 1.5, x + 1.5, y - 1.5); };
  return {dots: c => { dot(c, 4, 3); dot(c, 12, 9); }, dash, argillaceous_dash: dash,
    dash_dot: c => { line(c, 1, 3, 6, 3); dot(c, 10, 3); line(c, 8, 9, 13, 9); dot(c, 3, 9); },
    horizontal_dense: c => { line(c, 0, 2, 16, 2); line(c, 0, 6, 16, 6); line(c, 0, 10, 16, 10); },
    block_grid: blocks, chalk_grid: c => { blocks(c); line(c, 7, 0, 7, 6); line(c, 15, 6, 15, 12); },
    diagonal: c => { line(c, 0, 0.5, 16, 0.5); line(c, 0, 6.5, 16, 6.5); line(c, 3, 6, 6, 0.5); line(c, 10, 12, 13, 6.5); },
    diagonal_dense: slash, dolomitic_slash: slash, igneous_dash: slash, tuff_slashes: slash,
    waves: c => { for (const y of [3, 9]) { c.beginPath(); c.moveTo(0, y); c.quadraticCurveTo(4, y - 4, 8, y); c.quadraticCurveTo(12, y + 4, 16, y); c.stroke(); } },
    calcareous_clay: c => { line(c, 1, 4, 7, 4); line(c, 4, 1, 4, 4); line(c, 9, 10, 15, 10); line(c, 12, 7, 12, 10); },
    calcareous_t: c => { line(c, 1, 4, 7, 4); line(c, 4, 1, 4, 4); dot(c, 12, 9); },
    grid: c => { line(c, 0, 0.5, 16, 0.5); line(c, 0.5, 0, 0.5, 12); line(c, 8.5, 0, 8.5, 12); line(c, 0, 6.5, 16, 6.5); },
    pebbles: c => { ring(c, 4, 4); ring(c, 12, 9); }, macrofossils: c => { ring(c, 4, 4); dot(c, 4, 4); ring(c, 12, 9); dot(c, 12, 9); },
    foraminifera: c => { ring(c, 3, 4, 1.4); ring(c, 5.6, 4, 1.4); ring(c, 11, 9, 1.4); ring(c, 13.6, 9, 1.4); },
    square_symbols: c => { box(c, 2, 1); box(c, 10, 7); }, star_symbols: c => { star(c, 4, 3); star(c, 12, 9); },
    mica_symbols: c => { line(c, 2, 2, 4, 5, 6, 2); line(c, 10, 8, 12, 11, 14, 8); }, carbonaceous_bar: c => { c.fillRect(1, 2, 6, 1.6); c.fillRect(9, 8, 6, 1.6); },
    limestone_stringer: c => { line(c, 0, 3, 16, 3); line(c, 0, 8, 16, 8); line(c, 8, 3, 8, 8); },
    dolomite_stringer: c => { line(c, 0, 3, 16, 3); line(c, 0, 8, 16, 8); line(c, 6, 8, 9, 3); },
    triangles: tri, triangle_single: tri, carets: c => { line(c, 1, 6, 4, 2, 7, 6); line(c, 9, 11, 12, 7, 15, 11); },
    chevrons_left: c => { line(c, 6, 1, 2, 4, 6, 7); line(c, 14, 6, 10, 9, 14, 12); }, volcanic_v: vee,
    cross_diagonal: c => { line(c, 1, 1, 7, 7); line(c, 7, 1, 1, 7); line(c, 9, 6, 15, 12); line(c, 15, 6, 9, 12); },
    plus_symbols: cross, x_symbols: c => MARKS.cross_diagonal(c)};
})();
const TILES = new Map();
function tileOf(pattern) {                            // the pattern's tile at twice its size, clear behind the marks
  if (!MARKS[pattern]) return null;
  if (!TILES.has(pattern)) {
    const t = document.createElement("canvas"); t.width = 32; t.height = 24;
    const c = t.getContext("2d"); c.scale(2, 2); c.strokeStyle = c.fillStyle = "rgba(20,24,32,.62)"; c.lineWidth = 0.8;
    MARKS[pattern](c); TILES.set(pattern, {canvas: t, url: t.toDataURL()});
  }
  return TILES.get(pattern);
}
// a lithology, or a layer with the beds it holds, as a CSS background: one colour with its pattern, or a stripe per
// lithology of an interbedded layer, as wide as its share
function lithCss(name) {
  const k = lookOf(name), t = tileOf(k.pattern);
  return t ? `url(${t.url}) 0 0/16px 12px,${k.color}` : k.color;
}
function zoneCss(z, dir = "180deg") {
  if (!isMixed(z)) return lithCss(z.lithology);
  let at = 0;
  return `linear-gradient(${dir},${Object.entries(z.shares).map(([l, s]) => { const a = at; at += s; return `${lithColor(l)} ${a.toFixed(1)}% ${at.toFixed(1)}%`; }).join(",")})`;
}
const swatch = (css, title = "") => `<span class="swatch lith" style="background:${css}"${title ? ` title="${esc(title)}"` : ""}></span>`;
function zoneSays(z, w) {                             // a layer in words: "Sand"; "Sand, one thin bed"; "Interbedded: silt 65%, sand 35%"
  if (zoneKind(w) === "user") return zoneLabel(z, w);
  if (isMixed(z)) return `Interbedded: ${Object.entries(z.shares).map(([l, s]) => `${lithName(l).toLowerCase()} ${s < 1 ? "<1" : Math.round(s)}%`).join(", ")}`;
  return lithName(z.lithology) + (isThin(z) ? ", thin bed" : "");
}
const fmtZ = d => d == null ? "–" : String(+(+d).toFixed(2));       // a depth as it is read (2 decimals)
const fmtEnd = v => String(+(+v).toPrecision(3));                    // a scale's end: 150, 0.2, -0.15
const zoneThick = (z, unit) => `${fmtV(z.thickness)} ${unit}`;

// ---------- the viewer ----------
const COMPACT = ["GR", "RDEP", "PHIE", "SW", "RHOB", "PERM", "VQUAR"];    // a narrow viewer keeps the tracks of these curves first
const PANELS = 6;                                     // layers shown each on its own; more of them: neighbours together
const SHADES = ["#285aa6", "#b42318", "#2b7536", "#8f5300", "#6b4fa0", "#1f5fa8", "#b84e12", "#6b7280"];    // for a curve the reader adds

class LogView {
  constructor({compact = false, side = false, onpick = null, onexpand = null, onclose = null} = {}) {
    Object.assign(this, {compact, side, onpick, onexpand, onclose, run: null, extent: "interval", meta: null, tracks: [],
      panels: [], picked: [], marked: [], given: "", scrolls: new Map(), source: "all", query: "", find: "", only: new Set(), addTo: "new", seq: 0});
    this.el = document.createElement("div");
    this.el.className = `lgv${compact ? " compact" : ""}`; this.el.tabIndex = 0;
    this.el.onkeydown = ev => { if (!/INPUT|SELECT/.test(ev.target.tagName)) this.keys(ev); };
    this.el.addEventListener("scroll", ev => this.scrolls.set(ev.target, [ev.target.scrollLeft, ev.target.scrollTop]), true);
    new ResizeObserver(() => { if (this.meta && this.el.isConnected) this.redraw(); }).observe(this.el);
  }
  $(s) { return this.el.querySelector(s); }
  $$(s) { return [...this.el.querySelectorAll(s)]; }

  leaving() { this.focused = this.el.contains(document.activeElement) ? document.activeElement : null; }
  back() {                                            // what the browser drops from an element taken out: scrolling, the focus
    for (const [e, [x, y]] of this.scrolls) if (e.isConnected) { e.scrollLeft = x; e.scrollTop = y; } else this.scrolls.delete(e);
    if (this.focused) this.focused.focus({preventScroll: true});
  }

  // --- what is shown ---
  // a run's logs with `layers` picked and `marked` ones tinted; called again, only what changed since is taken up, so
  // the reader's own window, layers and tracks stay
  async open(run, {layers = [], marked = []} = {}) {
    const asked = String(layers), again = run === this.run, tint = String(marked) !== String(this.marked);
    const news = !again || asked !== this.given; this.marked = marked; this.given = asked;
    if (!again) { this.run = run; this.meta = null; }
    if (!again || (news && this.extent !== "interval")) { this.want = layers; await this.load("interval"); }
    else if (news && asked !== String(this.picked)) this.show(layers, false);
    else if (tint && this.meta) { this.chips(); this.redraw(); }
  }
  async load(extent) {                                // the extent's index; the layers wanted are the interval's
    const run = this.run, seq = ++this.seq;
    this.el.innerHTML = `<div class="lv-wait"><span class="spin"></span>Opening the logs…</div>`;
    try {
      const m = await api(`/api/run/${run}/logview?extent=${extent}`);
      if (seq !== this.seq) return;
      takeLooks(m.liths);
      this.extent = extent; this.meta = m; this.only.clear();
      this.curves = new Map(m.curves.map(c => [c.name, c]));
      this.tracks = m.tracks.map(t => ({...t, curves: t.curves.map(c => ({...c, scale: [...c.scale]}))}));
      this.flags = m.flags.map(f => f.name);
      this.frame();
      this.show(extent === "interval" ? this.want || [] : [], false);
    } catch (e) {
      if (seq === this.seq) this.el.innerHTML = `<div class="lv-wait"><div class="errbox">${esc(e.message)}</div></div>`;
    }
  }
  // the layers `ids`, each in a panel of its own zoomed to it; none: the whole extent
  show(ids, tell = true) {
    if (!this.meta) { this.want = ids; return; }
    const zs = this.meta.zones.filter(z => ids.includes(z.zone));
    this.picked = zs.map(z => z.zone); this.want = this.picked;
    let groups = zs.map(z => [z]);
    if (groups.length > PANELS) {                     // too many to each have a panel: neighbours in one
      const at = new Map(this.meta.zones.map((z, i) => [z.zone, i]));
      groups = zs.reduce((out, z) => { const g = out[out.length - 1]; if (g && at.get(z.zone) === at.get(g[g.length - 1].zone) + 1) g.push(z); else out.push([z]); return out; }, []);
    }
    this.panels = groups.length && groups.length <= PANELS ? groups.map(g => this.panel(g)) : [this.panel([])];     // still too many: the whole extent with them marked
    const focus = this.el.contains(document.activeElement);
    this.mount();
    if (focus && !this.el.contains(document.activeElement)) this.el.focus({preventScroll: true});
    if (tell && this.onpick && this.extent === "interval") this.onpick(this.picked);
  }
  panel(zones) {
    const m = this.meta, half = (m.step || 0) / 2;
    if (!zones.length) return {zones, fit: [m.top - half, m.base + half], lo: m.top - half, hi: m.base + half, top: m.top - half, base: m.base + half, data: null, seq: 0};
    const t = zones[0].top - half, b = zones[zones.length - 1].base + half, pad = Math.max((b - t) * 0.04, 1.5 * (m.step || 0.1));      // a sample or two of what lies around it, dimmed
    const fit = [Math.max(m.top - half, t - pad), Math.min(m.base + half, b + pad)];
    return {zones, fit, lo: fit[0], hi: fit[1], top: fit[0], base: fit[1], layer: [t, b], data: null, seq: 0};
  }
  step(n) {                                           // the layer above or below the one shown
    const zs = this.meta.zones, at = zs.findIndex(z => z.zone === (n > 0 ? this.picked[this.picked.length - 1] : this.picked[0]));
    const z = zs[at < 0 ? (n > 0 ? 0 : zs.length - 1) : at + n];
    if (z) this.show([z.zone]);
  }
  toggle(id) { this.show(this.picked.includes(id) ? this.picked.filter(x => x !== id) : [...this.picked, id]); }

  // --- the fixed parts ---
  frame() {
    const m = this.meta, Z = zoneWords(m), c = this.compact, word = Z.user || unitP(m) !== "L" ? "zones" : "layers", several = m.zones.length > 1;
    this.el.innerHTML = `<div class="lv-bar">${c ? "" : `<b>Log viewer</b>`}
        ${several ? `<div class="seg"><button data-a="prev" title="The ${word.slice(0, -1)} above (←)">‹</button><button data-a="whole" title="Every one of the ${word}, over the whole depth range">All ${word}</button><button data-a="next" title="The ${word.slice(0, -1)} below (→)">›</button></div><button class="btn small" data-a="key"></button>` : ""}
        ${c ? "" : `<span class="lgv-at"></span>`}<span class="grow"></span>
        ${c ? "" : `<div class="seg">${["interval", "well"].map(x => `<button data-x="${x}" class="${this.extent === x ? "on" : ""}">${x === "well" ? "Whole well" : "The interval"}</button>`).join("")}</div>
        <div class="seg" title="Show every curve, only those measured (in the LAS file), or only those Petrophys computed">${[["all", "All curves"], ["LAS", "Measured"], ["Petrophys", "Computed"]].map(([k, l]) => `<button data-src="${k}" class="${this.source === k ? "on" : ""}">${l}</button>`).join("")}</div>`}
        <div class="seg"><button data-a="out" title="Zoom out (−)">−</button><button data-a="fit" title="Back to all of it">Fit</button><button data-a="in" title="Zoom in (+)">+</button></div>
        ${c ? "" : `<button class="btn small" data-a="side">${this.side ? "Hide" : "Choose"} curves</button>`}
        ${this.onexpand ? `<button class="btn small" data-a="expand" title="Full screen, with every track">${c ? "⤢" : "Full screen ⤢"}</button>` : ""}
        ${this.onclose ? `<button class="btn small" data-a="close" title="Close the logs">${c ? "✕" : "Close ✕"}</button>` : ""}</div>
      ${several ? `<div class="lgv-layers"><span class="lgv-k">${cap(word)}</span><input class="lgv-find" placeholder="${Z.user ? "A name or depth" : "Id, rock or depth"}" aria-label="Find ${esc(Z.a)}" value="${esc(this.find)}"><div class="lgv-chips"></div></div>` : ""}
      <div class="lgv-legend"></div>
      <div class="lv-main">${c ? "" : `<canvas class="lv-over" title="The whole extent, what is on screen marked; click ${esc(Z.a)} to show it"></canvas>`}
        <div class="lgv-plot"><div class="lgv-in"><div class="lv-heads"></div><div class="lgv-panels"></div></div></div>
        <div class="lv-side"${this.side && !c ? "" : " hidden"}></div></div>
      <div class="lv-read"></div>`;
    const act = {whole: () => this.show([]), prev: () => this.step(-1), next: () => this.step(1), key: () => this.show(this.marked), in: () => this.zoom(0.5), out: () => this.zoom(2), fit: () => this.fit(),
      side: b => { this.side = !this.side; this.$(".lv-side").hidden = !this.side; b.textContent = `${this.side ? "Hide" : "Choose"} curves`; this.sideList(); this.redraw(); },
      expand: () => this.onexpand(this.extent === "interval" ? this.picked : []), close: () => this.onclose()};
    this.$$("[data-a]").forEach(b => b.onclick = () => act[b.dataset.a](b));
    this.$$("[data-x]").forEach(b => b.onclick = () => this.load(b.dataset.x));
    this.$$("[data-src]").forEach(b => b.onclick = () => { this.source = b.dataset.src; this.$$("[data-src]").forEach(x => x.classList.toggle("on", x === b)); this.redraw(); });
    const f = this.$(".lgv-find"); if (f) f.oninput = () => { this.find = f.value; this.chips(); };
    const ov = this.$(".lv-over"); if (ov) ov.onclick = ev => { const d = this.overAt(ev), z = this.zoneAt(d); if (z) this.show([z.zone]); };
    this.sideList();
  }
  tinted() { return new Set(this.extent === "interval" ? this.marked : []); }      // the layers the answer centres on: the interval's ids
  found() {                                           // the layers the filters leave: a lithology of the legend, a text or a depth
    const m = this.meta, q = this.find.trim().toLowerCase(), d = /^\d+(\.\d+)?$/.test(q) ? +q : null, half = m.step / 2;
    return m.zones.filter(z => (!this.only.size || [...this.only].some(l => l === "INTERBEDDED" ? isMixed(z) : z.lithology === l || (z.shares || {})[l]))
      && (!q || (d != null && d >= z.top - half && d <= z.base + half) || `${z.zone} ${zoneLabel(z, m)} ${zoneSays(z, m)}`.toLowerCase().includes(q)));
  }
  chips() {                                           // the list of layers: a click shows one on its own, its + adds it to compare
    const box = this.$(".lgv-chips"), ans = this.$('[data-a="key"]'); if (!box) return;
    const named = this.meta.zones.filter(z => this.tinted().has(z.zone)).map(z => fitText(zoneLabel(z, this.meta), 14));
    ans.hidden = !named.length; ans.textContent = `The answer's: ${named.join(", ")}`; ans.classList.toggle("on", [...this.marked].sort().join() === [...this.picked].sort().join());
    ans.title = `The ${named.length === 1 ? "one" : "ones"} the answer centres on, tinted on the logs: show ${named.length === 1 ? "it" : "them"} alone`;
    const m = this.meta, on = new Set(this.picked), key = this.tinted(), zs = this.found(), user = zoneKind(m) === "user", x = box.scrollLeft, y = box.scrollTop;
    box.innerHTML = zs.map(z => `<span class="lgv-chip${on.has(z.zone) ? " on" : ""}${key.has(z.zone) ? " key" : ""}" data-z="${z.zone}" title="${esc(`${zoneLabel(z, m)} · ${zoneSays(z, m)} · ${fmtZ(z.top)}–${fmtZ(z.base)} ${m.unit} · ${zoneThick(z, m.unit)}, ${fmtN(z.samples)} sample${z.samples === 1 ? "" : "s"}`)}">
        <button class="lgv-pick">${swatch(zoneCss(z))}<b>${esc(fitText(zoneLabel(z, m), 18))}</b>${user ? "" : `<span>${esc(fitText(isMixed(z) ? "Interbedded" : lithName(z.lithology), 16))}</span>`}<small>${esc(zoneThick(z, m.unit))}</small></button><button class="lgv-add" aria-label="${on.has(z.zone) ? "Take out of" : "Add to"} the comparison" title="${on.has(z.zone) ? "Take it out" : "Show it as well, to compare"}">${on.has(z.zone) ? "✓" : "+"}</button></span>`).join("")
      || `<span class="subtle">none</span>`;
    this.$$(".lgv-chip").forEach(c => { const id = c.dataset.z;
      c.querySelector(".lgv-pick").onclick = ev => { if (ev.ctrlKey || ev.metaKey || ev.shiftKey) this.toggle(id); else this.show([id]); };
      c.querySelector(".lgv-add").onclick = () => this.toggle(id); });
    box.scrollLeft = x; box.scrollTop = y;
  }
  reveal() {                                          // the list moved to the first layer picked
    const box = this.$(".lgv-chips"), c = box && box.querySelector(".lgv-chip.on"); if (!c) return;
    if (c.offsetLeft < box.scrollLeft || c.offsetLeft + c.offsetWidth > box.scrollLeft + box.clientWidth) box.scrollLeft = c.offsetLeft - 8;
    if (c.offsetTop < box.scrollTop || c.offsetTop + c.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = c.offsetTop - 2;
    this.scrolls.set(box, [box.scrollLeft, box.scrollTop]);
  }
  legend() {                                          // what is in view: each lithology with its look and share, each flag with its colour
    const m = this.meta, box = this.$(".lgv-legend"), by = new Map(), spans = this.panels.map(p => p.layer || p.fit);
    for (const r of m.lithology) for (const [t, b] of spans) { const d = Math.min(b, r.base) - Math.max(t, r.top); if (d > 0) by.set(r.lithology, (by.get(r.lithology) || 0) + d); }
    const all = [...by.values()].reduce((a, b) => a + b, 0) || 1, pct = s => s >= 99.5 && s < 100 ? ">99%" : s < 1 ? "<1%" : `${Math.round(s)}%`;
    const mixed = m.zones.find(z => isMixed(z) && spans.some(([t, b]) => z.top < b && z.base > t)), sel = this.picked.length > 0, list = m.zones.length > 1 && zoneKind(m) !== "user";
    const item = (id, css, name, note, title) => `<${list ? "button" : "span"} class="lgv-l${this.only.has(id) ? " on" : ""}" data-l="${esc(id)}" title="${esc(title)}">${swatch(css)}${esc(name)}${note ? ` <small>${note}</small>` : ""}</${list ? "button" : "span"}>`;
    box.innerHTML = `<span class="lgv-k">Lithology${sel ? " in view" : ""}</span>` + [...by].sort((a, b) => b[1] - a[1]).map(([l, d]) => item(l, lithCss(l), lithName(l), pct(100 * d / all), `${lithName(l)}: ${pct(100 * d / all)} of ${sel ? "what is shown" : "the depth range"}${list ? "; click to list only the layers that hold it" : ""}`)).join("")
      + (mixed ? item("INTERBEDDED", zoneCss(mixed), "Interbedded", "", "Thin beds of two lithologies or more, taken together as one layer: the lithology column shows each bed; the swatch, the share of each") : "")
      + (m.flags.length ? `<span class="lgv-k flags">Flags</span>` + m.flags.map(f => `<button class="lgv-f${this.flags.includes(f.name) ? "" : " off"}" data-f="${esc(f.name)}" title="${esc(`${f.name}: ${f.about}. Set on ${f.share}% of the samples; click to ${this.flags.includes(f.name) ? "hide" : "show"} it`)}"><i style="background:${f.color}"></i>${esc(f.label)}${f.share ? "" : " <small>none here</small>"}</button>`).join("") : "")
      + (m.flags_absent.length ? `<span class="lgv-absent">Not computed: ${m.flags_absent.map(f => `<span title="${esc(`${f.name}: ${f.about}.`)}">${esc(f.label.toLowerCase())}</span>`).join(", ")}</span>` : "");
    if (list) this.$$("[data-l]").forEach(b => b.onclick = () => { const l = b.dataset.l; if (!this.only.delete(l)) this.only.add(l); this.legend(); this.chips(); });
    this.$$("[data-f]").forEach(b => b.onclick = () => { const f = b.dataset.f; this.flags = this.flags.includes(f) ? this.flags.filter(x => x !== f) : m.flags.map(x => x.name).filter(x => x === f || this.flags.includes(x)); this.legend(); this.sideList(); this.redraw(); this.fetch(0); });
  }
  mount() {                                           // a canvas per panel, each layer's under its name
    const m = this.meta, box = this.$(".lgv-panels"), named = !!this.panels[0].zones.length;
    box.innerHTML = this.panels.map((p, i) => `<section class="lgv-panel" data-p="${i}">${named ? `<div class="lgv-cap">${p.zones.length === 1 ? `${swatch(zoneCss(p.zones[0]))}<b>${esc(zoneLabel(p.zones[0], m))}</b> ${zoneKind(m) === "user" ? "" : esc(zoneSays(p.zones[0], m))}` : `<b>${esc(zoneLabel(p.zones[0], m))}–${esc(zoneLabel(p.zones[p.zones.length - 1], m))}</b> ${p.zones.length} neighbours`}
        <span class="subtle">${fmtZ(p.zones[0].top)}–${fmtZ(p.zones[p.zones.length - 1].base)} ${esc(m.unit)} · ${p.zones.length === 1 ? `${zoneThick(p.zones[0], m.unit)}, ${fmtN(p.zones[0].samples)} sample${p.zones[0].samples === 1 ? "" : "s"}` : ""}</span>${this.panels.length > 1 ? `<button class="link" data-rm="${i}" title="Take it out">✕</button>` : ""}</div>` : ""}<canvas></canvas></section>`).join("");
    this.panels.forEach((p, i) => { p.canvas = box.children[i].querySelector("canvas"); this.wire(p); });
    this.$$("[data-rm]").forEach(b => b.onclick = () => { const gone = this.panels[+b.dataset.rm].zones.map(z => z.zone); this.show(this.picked.filter(x => !gone.includes(x))); });
    this.$$('[data-a="whole"]').forEach(b => b.classList.toggle("on", !named));
    this.chips(); this.reveal(); this.legend(); this.read(null); this.redraw(); this.fetch(0);
  }

  // --- depth windows ---
  window(p, top, base) {                              // set a panel's window, inside its limits and no thinner than a few samples
    const least = 4 * (this.meta.step || 0.1), span = Math.min(p.hi - p.lo, Math.max(least, base - top));
    p.top = Math.max(p.lo, Math.min(p.hi - span, top)); p.base = p.top + span;
    this.draw(p); this.over(); this.at(); this.fetch(140, p);
  }
  zoom(f, p, at) {
    for (const q of p ? [p] : this.panels) {
      const m = this.meta, c = at ?? (q.top + q.base) / 2;
      if (f > 1 && q.layer && q.base - q.top >= (q.hi - q.lo) * 0.999) { q.lo = m.top - m.step / 2; q.hi = m.base + m.step / 2; }     // out past a layer: what lies around it
      this.window(q, c - (c - q.top) * f, c + (q.base - c) * f);
    }
  }
  fit() { for (const p of this.panels) { [p.lo, p.hi] = p.fit; this.window(p, ...p.fit); } }
  names() { return [...new Set([...this.shown().flatMap(t => t.curves.map(c => c.name)), ...this.flags])]; }
  fetch(wait, only) {                                 // the curves of each window (with a margin), after a short pause
    for (const p of only ? [only] : this.panels) {
      clearTimeout(p.timer);
      p.timer = setTimeout(async () => {
        const seq = ++p.seq, span = p.base - p.top, pad = Math.max(span / 2, 3 * this.meta.step), points = Math.max(1200, 3 * ((p.canvas && p.canvas.clientHeight) || 700));
        try {
          const d = await api(`/api/run/${this.run}/logdata?extent=${this.extent}&top=${p.top - pad}&base=${p.base + pad}&points=${points}&curves=${encodeURIComponent(this.names().join(","))}`);
          if (seq === p.seq) { p.data = d; this.draw(p); this.at(); }
        } catch (e) { toast(e.message); }
      }, wait);
    }
  }

  // --- the tracks ---
  info(name) { return this.curves.get(name) || {name, unit: "", scale: [0, 1], kind: "curve", source: "Petrophys", about: ""}; }
  shown() {                                           // the tracks after the source filter and, in a narrow viewer, as many as fit
    const on = c => this.source === "all" || this.info(c.name).source === this.source;
    let ts = this.tracks.map(t => ({...t, curves: t.curves.filter(on)})).filter(t => t.curves.length);
    if (this.compact) {
      const room = Math.max(3, Math.floor((this.el.clientWidth - this.fixed().W) / 90));
      const rank = t => { const k = COMPACT.findIndex(n => t.curves.some(c => c.name === n)); return k < 0 ? 99 : k; };
      const keep = new Set([...ts].sort((a, b) => rank(a) - rank(b)).slice(0, room)); ts = ts.filter(t => keep.has(t));
    }
    return ts;
  }
  fixed() {                                           // the columns that are always there: depth, lithology, layers, flags
    const m = this.meta, user = zoneKind(m) === "user", one = m.zones.length < 2 && !user, f = this.compact ? 12 : 17;
    const lay = one ? 0 : user ? Math.max(46, Math.min(120, Math.max(...m.zones.map(z => zoneLabel(z, m).length), 2) * 6 + 12)) : 46, lith = this.compact ? 40 : 72;
    return {dep: 56, lith, lay, flag: f, W: 56 + lith + lay + f * this.flags.length};
  }
  layout() {
    const box = this.$(".lgv-panels"), bar = box.offsetWidth - box.clientWidth;                     // the panels' scroll bar
    const g = this.fixed(), ts = this.shown(), W = Math.max(200, this.$(".lgv-plot").clientWidth - bar), least = this.compact ? 84 : 92;
    const sum = ts.reduce((a, t) => a + (t.width || 1.2), 0) || 1, unit = (W - g.W) / sum;
    let widths = ts.map(t => Math.max(least, Math.floor(unit * (t.width || 1.2))));
    const spare = W - g.W - widths.reduce((a, b) => a + b, 0); if (spare < 0 && W - g.W >= least * ts.length) widths = ts.map(() => Math.floor((W - g.W) / ts.length));
    let x = g.dep + g.lith + g.lay;
    const fx = this.flags.map(() => (x += g.flag) - g.flag), at = widths.map(w => (x += w) - w);
    return {...g, ts, widths, at, fx, bar, W: x};
  }
  redraw() {
    if (!this.meta || !this.$(".lv-heads")) return;
    this.g = this.layout(); this.heads();
    for (const p of this.panels) this.draw(p);
    this.over(); this.at();
  }
  heads() {
    const g = this.g, m = this.meta, flag = new Map(m.flags.map(f => [f.name, f])), px = w => `style="width:${w}px"`;
    this.$(".lgv-in").style.width = `${g.W + g.bar}px`;
    this.$(".lv-heads").innerHTML = `<div class="lvh" ${px(g.dep)}><b>Depth</b><small>${esc(m.unit)}</small></div><div class="lvh" ${px(g.lith)}><b title="Each bed of the lithology reading">${this.compact ? "Lith" : "Lithology"}</b></div>${g.lay ? `<div class="lvh" ${px(g.lay)}><b>${zoneKind(m) === "user" ? "Zones" : unitP(m) === "L" ? "Layer" : "Zone"}</b></div>` : ""}`
      + this.flags.map(f => `<div class="lvh lvf" ${px(g.flag)} title="${esc(`${f}: ${flag.get(f).about}`)}"><span>${esc(flag.get(f).label)}</span></div>`).join("")
      + g.ts.map((t, i) => `<div class="lvh" ${px(g.widths[i])}><b title="${esc(t.title)}">${esc(t.title)}</b>${t.curves.map(c => { const u = this.info(c.name), las = u.source === "LAS", css = t.stacked ? "" : `border-top-style:${c.marker ? "dotted" : c.dash === "--" ? "dashed" : c.dash === ":" ? "dotted" : "solid"};`;
        return `<div class="lvcv${t.stacked ? " vol" : ""}" data-cv="${esc(c.name)}" style="${css}${t.stacked ? "" : `color:${c.color}`}" title="${esc([c.name, u.about, u.unit, las ? "measured: in the LAS file" : "computed by Petrophys"].filter(Boolean).join(" · "))}">${t.stacked ? `${swatch(this.volCss(c))}<b>${esc(c.name)}</b><i></i>` : `<span>${fmtEnd(c.scale[0])}</span><b>${esc(c.name)}</b><i></i><span>${fmtEnd(c.scale[1])}</span>`}</div>`; }).join("")}${t.log ? "<small>log scale</small>" : ""}</div>`).join("");
  }
  volCss(c) { const t = tileOf(c.pattern); return t ? `url(${t.url}) 0 0/16px 12px,${c.color}` : c.color; }
  ink(c, look) {                                      // a lithology's colour, then its pattern over it
    const t = tileOf(look.pattern); if (!t) return null;
    const p = c.createPattern(t.canvas, "repeat"); p.setTransform(new DOMMatrix().scale(0.5)); return p;
  }
  draw(p) {
    const g = this.g, cv = p.canvas, m = this.meta, H = cv && cv.isConnected ? cv.clientHeight : 0, dpr = window.devicePixelRatio || 1; if (!g || !H) return;
    cv.width = g.W * dpr; cv.height = H * dpr; cv.style.width = `${g.W}px`;
    const c = cv.getContext("2d"), sheet = getComputedStyle(this.$(".lgv-plot")), css = v => sheet.getPropertyValue(v).trim();
    const K = {line: css("--line-2"), faint: css("--faint"), muted: css("--muted"), navy: css("--navy"), ink: css("--ink"), surface: css("--surface"), soft: css("--surface-2"), accent: css("--accent"), mono: css("--mono") || "monospace", sans: css("--sans") || "sans-serif"};
    c.setTransform(dpr, 0, 0, dpr, 0, 0); c.fillStyle = K.surface; c.fillRect(0, 0, g.W, H);
    const span = p.base - p.top, y = d => (d - p.top) / span * H, st = niceStep(span, Math.max(3, H / 56)), ticks = [];
    for (let d = Math.ceil(p.top / st) * st; d <= p.base + 1e-9; d += st) ticks.push(+d.toFixed(6));
    c.font = `11px ${K.mono}`; c.textBaseline = "middle"; c.textAlign = "right"; c.lineWidth = 1;
    for (const d of ticks) { c.fillStyle = K.muted; if (y(d) > 6 && y(d) < H - 6) c.fillText(String(d), g.dep - 8, y(d)); c.strokeStyle = K.faint; c.beginPath(); c.moveTo(g.dep - 5, y(d)); c.lineTo(g.dep, y(d)); c.stroke(); }
    for (const r of m.lithology) {                    // each bed of the lithology reading
      if (r.base < p.top || r.top > p.base) continue;
      const k = lookOf(r.lithology), y0 = y(r.top), h = Math.max(0.6, y(r.base) - y0); c.fillStyle = k.color; c.fillRect(g.dep, y0, g.lith, h);
      const ink = h > 4 && this.ink(c, k); if (ink) { c.fillStyle = ink; c.fillRect(g.dep, y0, g.lith, h); }
    }
    this.drawLayers(c, p, y, H, K);
    const D = p.data;
    g.ts.forEach((t, i) => this.drawTrack(c, t, g.at[i], g.widths[i], D, y, H, ticks, K, p));
    this.drawFlags(c, D, y, H, K);
    if (p.layer) {                                    // what lies outside the layer, dimmed; its limits drawn
      const a = y(p.layer[0]), b = y(p.layer[1]); c.fillStyle = K.surface; c.globalAlpha = 0.66; if (a > 0) c.fillRect(g.dep, 0, g.W - g.dep, a); if (b < H) c.fillRect(g.dep, b, g.W - g.dep, H - b); c.globalAlpha = 1;
      c.strokeStyle = K.accent; c.lineWidth = 1.5; for (const v of [a, b]) if (v >= 0 && v <= H) { c.beginPath(); c.moveTo(g.dep, v); c.lineTo(g.W, v); c.stroke(); }
    }
    if (p.cur != null) { c.strokeStyle = K.ink; c.globalAlpha = 0.5; c.lineWidth = 1; c.beginPath(); c.moveTo(g.dep, y(p.cur)); c.lineTo(g.W, y(p.cur)); c.stroke(); c.globalAlpha = 1; }
  }
  drawLayers(c, p, y, H, K) {
    const g = this.g, m = this.meta, half = m.step / 2, on = new Set(this.picked), key = this.tinted(), x = g.dep + g.lith, user = zoneKind(m) === "user"; if (!g.lay) return;
    c.textAlign = "center"; c.font = `700 10px ${user ? K.sans : K.mono}`;
    for (const z of m.zones) {
      if (z.base + half < p.top || z.top - half > p.base) continue;
      const y0 = y(z.top - half), y1 = y(z.base + half), lit = on.has(z.zone) && !p.layer;
      c.fillStyle = lit ? "rgba(239,103,25,.16)" : key.has(z.zone) && !p.layer ? "rgba(40,90,166,.14)" : K.soft; c.fillRect(x + 1, y0, g.lay - 2, y1 - y0);
      if (z.shares) { c.fillStyle = K.faint; c.fillRect(x + 1, y0, 2, y1 - y0); }                   // thin beds: an edge on the left
      c.strokeStyle = K.line; c.strokeRect(x + 1, y0, g.lay - 2, y1 - y0);
      if (y1 - y0 > 11) { c.fillStyle = K.navy; c.fillText(fitText(zoneLabel(z, m), Math.max(2, Math.floor((g.lay - 6) / 6))), x + g.lay / 2, Math.max(7, Math.min(H - 7, (Math.max(0, y0) + Math.min(H, y1)) / 2))); }
      if ((lit || key.has(z.zone)) && !p.layer) { c.fillStyle = lit ? "rgba(239,103,25,.10)" : "rgba(40,90,166,.06)"; c.fillRect(x + g.lay, y0, g.W - x - g.lay, y1 - y0); }
    }
  }
  drawTrack(c, t, x0, W, D, y, H, ticks, K, p) {
    const m = this.meta, half = m.step / 2, first = t.curves[0];
    c.save(); c.beginPath(); c.rect(x0, 0, W, H); c.clip();
    c.strokeStyle = K.line; c.lineWidth = 1; c.beginPath();
    if (t.log && first) { const [a, b] = first.scale.map(v => Math.log10(Math.max(v, 1e-9))); for (let e = Math.ceil(Math.min(a, b)); e <= Math.max(a, b); e++) { const x = x0 + (e - a) / (b - a) * W; c.moveTo(x, 0); c.lineTo(x, H); } }
    else for (let q = 1; q < 4; q++) { c.moveTo(x0 + q * W / 4, 0); c.lineTo(x0 + q * W / 4, H); }
    for (const d of ticks) { c.moveTo(x0, y(d)); c.lineTo(x0 + W, y(d)); }
    c.stroke();
    if (D && D.depth.length) {
      const dep = D.depth, X = this.scaler(t, x0, W), gap = 1.6 * m.step * D.every, few = Math.abs(y(dep[0] + m.step * D.every) - y(dep[0])) > 11;
      const cols = new Map(t.curves.map(cu => [cu.name, (D.values[cu.name] || []).map(v => v == null ? null : X(cu, v))]));
      const each = (xs, f) => { let cur = []; const put = () => { if (cur.length) f(cur); cur = []; };                  // the unbroken stretches of a curve
        for (let j = 0; j < xs.length; j++) { if (xs[j] == null || !isFinite(xs[j]) || (cur.length && dep[j] - dep[cur[cur.length - 1]] > gap)) put(); if (xs[j] != null && isFinite(xs[j])) cur.push(j); } put(); };
      const reach = s => { const a = s[0], b = s[s.length - 1]; return [y(dep[a] - half * D.every), ...s.map(j => y(dep[j])), y(dep[b] + half * D.every)]; };
      if (t.stacked) this.drawVolumes(c, t, x0, W, D, each, reach);
      else {
        for (const cu of t.curves) {                  // the shadings first, the curves over them
          const xs = cols.get(cu.name), k = cu.fill || cu.cross; if (!k || !xs) continue;
          const to = cu.cross ? cols.get(cu.cross.with) : null; if (cu.cross && !to) continue;
          const hit = xs.map((v, j) => v == null ? null : !to ? v : to[j] == null || (cu.cross.side === "left" ? to[j] >= v : to[j] <= v) ? null : v);
          c.fillStyle = k.color; c.globalAlpha = Math.min(0.85, k.alpha + 0.12);
          each(hit, s => { const ys = reach(s), l = s.map(j => hit[j]), r = s.map(j => to ? to[j] : cu.fill.to === "left" ? x0 : x0 + W), ext = a => [a[0], ...a, a[a.length - 1]];
            c.beginPath(); ext(l).forEach((v, i) => i ? c.lineTo(v, ys[i]) : c.moveTo(v, ys[i])); ext(r).reverse().forEach((v, i) => c.lineTo(v, ys[ys.length - 1 - i])); c.closePath(); c.fill(); });
          c.globalAlpha = 1;
        }
        for (const cu of t.curves) {
          const xs = cols.get(cu.name); if (!xs) continue; c.strokeStyle = c.fillStyle = cu.color; c.lineWidth = 1.3; c.setLineDash(cu.dash === "--" ? [5, 3] : cu.dash === ":" ? [1.5, 2.5] : []);
          if (cu.marker) { c.setLineDash([]); xs.forEach((v, j) => { if (v == null) return; const q = y(dep[j]); c.beginPath(); if (cu.marker === "o") c.arc(v, q, 2.6, 0, 7); else { c.moveTo(v - 2.6, q - 2.6); c.lineTo(v + 2.6, q + 2.6); c.moveTo(v + 2.6, q - 2.6); c.lineTo(v - 2.6, q + 2.6); } c.stroke(); }); continue; }
          each(xs, s => { c.beginPath(); s.forEach((j, i) => i ? c.lineTo(xs[j], y(dep[j])) : c.moveTo(xs[j], y(dep[j]))); c.stroke(); if (few || s.length === 1) for (const j of s) { c.beginPath(); c.arc(xs[j], y(dep[j]), 1.9, 0, 7); c.fill(); } });
          c.setLineDash([]);
        }
      }
    }
    c.strokeStyle = K.faint; c.lineWidth = 1; c.setLineDash([2, 3]); c.beginPath();
    if (m.zones.length < 400) for (const z of m.zones) { const v = y(z.top - half); if (v > 0 && v < H) { c.moveTo(x0, v); c.lineTo(x0 + W, v); } }
    if (!p.layer && m.zones.length * 4 > H) c.beginPath();                                          // too many to part: no lines
    c.stroke(); c.setLineDash([]); c.restore();
    c.strokeStyle = K.line; c.beginPath(); c.moveTo(x0 + 0.5, 0); c.lineTo(x0 + 0.5, H); c.stroke();
  }
  scaler(t, x0, W) {
    return (cu, v) => {
      const [l, r] = cu.scale; let f;
      if (t.log) { if (!(v > 0)) return null; const a = Math.log10(Math.max(l, 1e-9)), b = Math.log10(Math.max(r, 1e-9)); f = (Math.log10(v) - a) / (b - a); } else f = (v - l) / (r - l);
      return x0 + Math.max(-0.03, Math.min(1.03, f)) * W;
    };
  }
  drawVolumes(c, t, x0, W, D, each, reach) {          // the volumes side by side, each from where the one before it ends
    let from = D.depth.map(() => 0);
    for (const cu of t.curves) {
      const v = D.values[cu.name] || [], to = from.map((a, j) => a == null || v[j] == null ? null : a + Math.max(0, v[j])), base = from;
      each(to, s => { const ys = reach(s), ext = a => [a[0], ...a, a[a.length - 1]], px = a => x0 + Math.min(1, a) * W;
        c.beginPath(); ext(s.map(j => px(to[j]))).forEach((q, i) => i ? c.lineTo(q, ys[i]) : c.moveTo(q, ys[i])); ext(s.map(j => px(base[j]))).reverse().forEach((q, i) => c.lineTo(q, ys[ys.length - 1 - i])); c.closePath();
        c.fillStyle = cu.color; c.fill(); const ink = this.ink(c, cu); if (ink) { c.fillStyle = ink; c.fill(); } });
      from = to;
    }
  }
  drawFlags(c, D, y, H, K) {
    const g = this.g, m = this.meta, look = new Map(m.flags.map(f => [f.name, f])); if (!D || !D.depth.length) return;
    const half = m.step * D.every / 2;
    this.flags.forEach((f, i) => { const v = D.values[f] || [], x = g.fx[i], runs = [];
      v.forEach((s, j) => { if (!(s > 0)) return; const last = runs[runs.length - 1]; if (last && last[1] === j - 1) last[1] = j; else runs.push([j, j]); });
      c.strokeStyle = K.line; c.beginPath(); c.moveTo(x + 0.5, 0); c.lineTo(x + 0.5, H); c.stroke(); c.fillStyle = look.get(f).color;
      for (const [a, b] of runs) {
        const y0 = y(D.depth[a] - half), h = y(D.depth[b] + half) - y0; c.fillRect(x + 3, y0, g.flag - 5, Math.max(1, h));
        if (f === "BAD_HOLE" && g.at.length) { c.globalAlpha = 0.08; c.fillRect(g.at[0], y0, g.W - g.at[0], h); c.globalAlpha = 1; }      // across the tracks, as Petrophys shades it
      } });
  }
  over() {                                            // the whole extent in a strip, the windows on screen marked
    const cv = this.$(".lv-over"), m = this.meta; if (!cv) return;
    const H = cv.parentElement.clientHeight, dpr = window.devicePixelRatio || 1, half = m.step / 2, y = d => (d - m.top + half) / ((m.base - m.top + 2 * half) || 1) * H;
    cv.height = H * dpr; cv.width = 40 * dpr; cv.style.height = `${H}px`;
    const c = cv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, 40, H);
    for (const r of m.lithology) { c.fillStyle = lithColor(r.lithology); c.fillRect(9, y(r.top), 22, Math.max(0.5, y(r.base) - y(r.top))); }
    c.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim(); c.lineWidth = 2;
    for (const p of this.panels) { const h = Math.max(5, y(p.base) - y(p.top)), a = Math.max(1, Math.min(H - h - 1, y(p.top))); c.strokeRect(5, a, 30, h); }
  }
  overAt(ev) { const r = this.$(".lv-over").getBoundingClientRect(), m = this.meta; return m.top + (ev.clientY - r.top) / r.height * (m.base - m.top); }
  zoneAt(d) { const half = this.meta.step / 2; return this.meta.zones.find(z => d >= z.top - half && d <= z.base + half); }

  // --- reading and moving ---
  at() {                                              // what is on screen, in the bar
    const p = this.panels[0], el = this.$(".lgv-at"); if (!el) return;
    const m = this.meta, every = p.data ? p.data.every : 1, n = this.panels.length;
    el.textContent = n > 1 ? `${n} ${zoneWords(m).many} to compare` : `${fmtZ(p.top)}–${fmtZ(p.base)} ${m.unit}${every > 1 ? ` · 1 sample in ${every}` : ""}`;
  }
  read(p) {                                           // the depth under the pointer: its layer, bed and flags below, each curve's value in its head
    const el = this.$(".lv-read"), m = this.meta, D = p && p.data, Z = zoneWords(m);
    this.$$("[data-cv]").forEach(h => h.classList.remove("at"));
    if (!D || !D.depth.length || p.cur == null) { el.innerHTML = `<span>${this.picked.length ? "Add another with its + to compare." : `Click ${esc(Z.a)} to show it on its own.`} Scroll moves along depth, Ctrl + scroll zooms.</span>`; return; }
    let lo = 0, hi = D.depth.length - 1; while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (D.depth[mid] < p.cur) lo = mid; else hi = mid; }
    const k = Math.abs(D.depth[lo] - p.cur) <= Math.abs(D.depth[hi] - p.cur) ? lo : hi, d = D.depth[k], z = this.zoneAt(d), bed = m.lithology.find(r => d >= r.top && d <= r.base);
    const set = m.flags.filter(f => this.flags.includes(f.name) && (D.values[f.name] || [])[k] > 0);
    el.innerHTML = `<b>${fmtZ(d)} ${esc(m.unit)}</b>${z ? `<span><span class="zone${Z.user ? " named" : ""}">${esc(zoneLabel(z, m))}</span>${isMixed(z) ? " interbedded" : ""}</span>` : `<span class="subtle">outside ${Z.the}</span>`}${bed ? `<span>${swatch(lithCss(bed.lithology))}${esc(lithName(bed.lithology))}</span>` : ""}${set.map(f => `<span class="lgv-f"><i style="background:${f.color}"></i>${esc(f.label)}</span>`).join("")}`;
    this.$$("[data-cv]").forEach(h => {                // the name and the value whole; the unit where there is room for it
      const name = h.dataset.cv, v = (D.values[name] || [])[k], said = fmtV(v), unit = v == null ? "" : this.info(name).unit || "";
      const room = h.dataset.room ||= Math.floor((h.parentElement.clientWidth - (h.classList.contains("vol") ? 32 : 12)) / 6.4);    // characters of the head's type
      h.classList.add("at"); h.querySelector("i").textContent = unit && name.length + said.length + unit.length + 2 <= room ? `${said} ${unit}` : said; });
  }
  wire(p) {
    const cv = p.canvas, depth = ev => { const r = cv.getBoundingClientRect(); return p.top + (ev.clientY - r.top) / r.height * (p.base - p.top); };
    cv.onwheel = ev => {
      const span = p.base - p.top, d = ev.deltaY / cv.clientHeight * span;
      if (ev.ctrlKey || ev.metaKey) { ev.preventDefault(); this.zoom(Math.exp(Math.max(-1, Math.min(1, ev.deltaY * 0.004))), p, depth(ev)); return; }
      if (Math.abs(ev.deltaX) > Math.abs(ev.deltaY) || (d > 0 ? p.base >= p.hi - 1e-9 : p.top <= p.lo + 1e-9)) return;      // nothing further that way: the page scrolls
      ev.preventDefault(); this.window(p, p.top + d, p.base + d); };
    cv.onmousedown = ev => { p.drag = {y: ev.clientY, top: p.top, base: p.base}; ev.preventDefault(); };
    cv.onmousemove = ev => {
      if (p.drag && Math.abs(ev.clientY - p.drag.y) > 2) { const dd = (p.drag.y - ev.clientY) / cv.clientHeight * (p.drag.base - p.drag.top); cv.style.cursor = "grabbing"; this.window(p, p.drag.top + dd, p.drag.base + dd); return; }
      p.cur = depth(ev); this.draw(p); this.read(p); };
    const up = ev => { const g = p.drag; p.drag = null; cv.style.cursor = ""; if (!g || Math.abs(ev.clientY - g.y) >= 3 || p.layer) return; const z = this.zoneAt(depth(ev)); if (z && this.meta.zones.length > 1) this.show([z.zone]); };      // a click on a layer shows it
    cv.onmouseup = up; cv.onmouseleave = () => { p.drag = null; p.cur = null; this.draw(p); this.read(null); };
  }
  keys(ev) {
    if (!this.meta || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const pan = f => { const go = this.panels.filter(p => f > 0 ? p.base < p.hi - 1e-9 : p.top > p.lo + 1e-9); for (const p of go) { const s = (p.base - p.top) * f; this.window(p, p.top + s, p.base + s); } return go.length > 0; };
    const k = {ArrowLeft: () => this.step(-1), ArrowRight: () => this.step(1), "+": () => this.zoom(0.5), "=": () => this.zoom(0.5), "-": () => this.zoom(2), "0": () => this.fit(),
      ArrowDown: () => pan(0.2), ArrowUp: () => pan(-0.2)}[ev.key];
    if (k && k() !== false) ev.preventDefault();      // nothing further that way: the page scrolls
  }

  // --- the curves: the tracks as they stand, and every curve of the well to add ---
  sideList() {
    const side = this.$(".lv-side"), m = this.meta; if (!side || !this.side || this.compact) return;
    const tag = n => { const las = this.info(n).source === "LAS"; return `<span class="lv-tag ${las ? "las" : "pp"}">${las ? "LAS" : "PP"}</span>`; };
    const shown = new Set([...this.tracks.flatMap(t => t.curves.map(c => c.name)), ...this.flags]), q = this.query.trim().toLowerCase();
    const list = m.curves.filter(c => !q || `${c.name} ${c.about} ${c.family || ""}`.toLowerCase().includes(q));
    side.innerHTML = `<div class="lv-sh">Tracks</div>${this.tracks.map((t, i) => `<div class="lv-track"><div class="lv-th"><b>${esc(t.title)}</b><span class="grow"></span>
        ${t.stacked ? "" : `<button class="link" data-log="${i}" title="Switch between a linear and a logarithmic scale">${t.log ? "log" : "linear"}</button>`}<button class="link" data-del="${i}" title="Remove the track">remove</button></div>
        ${t.curves.map((c, k) => `<div class="lv-cv">${t.stacked ? swatch(this.volCss(c)) : `<span class="lv-dot" style="background:${c.color}"></span>`}${tag(c.name)}<b>${esc(c.name)}</b>${t.stacked ? "" : `<input data-s="${i},${k},0" value="${c.scale[0]}" title="The value at the track's left edge"><input data-s="${i},${k},1" value="${c.scale[1]}" title="The value at the track's right edge">`}<button class="link" data-rmc="${i},${k}" title="Take the curve off the track">✕</button></div>`).join("")}</div>`).join("")}
      <div class="lv-sh" style="margin-top:14px">Every curve <span class="subtle">· ${m.curves.length}</span></div>
      <input class="lv-q" placeholder="Find a curve" value="${esc(this.query)}">
      <div class="lv-add">Add to <select><option value="new">a new track</option>${this.tracks.map((t, i) => `<option value="${i}"${this.addTo === String(i) ? " selected" : ""}>${esc(t.title)}</option>`).join("")}</select></div>
      ${[["LAS", "Measured: in the LAS file"], ["Petrophys", "Computed by Petrophys"]].map(([src, head]) => { const part = list.filter(c => c.source === src);
        return `<div class="lv-gh"><span class="lv-tag ${src === "LAS" ? "las" : "pp"}">${src === "LAS" ? "LAS" : "PP"}</span>${head} <span class="subtle">· ${part.length}</span></div>
          <div class="lv-list">${part.map(c => `<button class="lv-item${shown.has(c.name) ? " on" : ""}" data-add="${esc(c.name)}" title="${esc([c.about, c.unit].filter(Boolean).join(" · "))}">
            <b>${esc(c.name)}</b><small>${esc(c.kind === "curve" ? (c.unit || "") : c.kind)}</small><span class="grow"></span><span>${shown.has(c.name) ? "shown" : "add"}</span></button>`).join("") || `<div class="subtle" style="padding:4px 2px">none</div>`}</div>`; }).join("")}`;
    const on = (a, f) => this.$$(`[data-${a}]`).forEach(b => b.onclick = () => { f(...b.dataset[a].split(",").map(x => /^\d+$/.test(x) ? +x : x)); this.changed(); });
    on("log", i => { this.tracks[i].log = !this.tracks[i].log; });
    on("del", i => { this.tracks.splice(i, 1); this.addTo = "new"; });
    on("rmc", (i, k) => { this.tracks[i].curves.splice(k, 1); this.tracks = this.tracks.filter(t => t.curves.length); this.addTo = "new"; });
    this.$$("[data-add]").forEach(b => b.onclick = () => { this.add(b.dataset.add); this.changed(); });
    this.$$("[data-s]").forEach(inp => inp.onchange = () => { const [i, k, e] = inp.dataset.s.split(",").map(Number), v = parseFloat(inp.value); if (isFinite(v)) { this.tracks[i].curves[k].scale[e] = v; this.redraw(); } });
    const f = this.$(".lv-q"); f.oninput = () => { this.query = f.value; const at = f.selectionStart; this.sideList(); const n = this.$(".lv-q"); n.focus(); n.setSelectionRange(at, at); };
    this.$(".lv-add select").onchange = ev => { this.addTo = ev.target.value; };
  }
  add(name) {                                         // a curve put on (or taken off) the plot
    const c = this.info(name), flag = this.meta.flags.some(f => f.name === name);
    if (this.flags.includes(name)) this.flags = this.flags.filter(f => f !== name);
    else if (flag) this.flags = this.meta.flags.map(f => f.name).filter(f => f === name || this.flags.includes(f));
    else if (this.tracks.some(t => t.curves.some(x => x.name === name))) { this.tracks.forEach(t => { t.curves = t.curves.filter(x => x.name !== name); }); this.tracks = this.tracks.filter(t => t.curves.length); this.addTo = "new"; }
    else {
      const t = this.addTo === "new" ? null : this.tracks[+this.addTo], cu = {name, scale: [...c.scale], dash: "-", color: SHADES[((t ? t.curves.length + 3 : this.tracks.length)) % SHADES.length]};
      if (t && !t.stacked) t.curves.push(cu); else this.tracks.push({title: name, log: !!c.log, width: 1.2, curves: [cu]});
    }
  }
  changed() { this.sideList(); this.legend(); this.redraw(); this.fetch(0); }
}

// ---------- full screen ----------
let LV_FULL = null;
function openViewer(run, layers = [], marked = []) {
  closeViewer();
  const box = document.createElement("div"); box.id = "lv"; box.className = "lv"; document.body.appendChild(box);
  LV_FULL = new LogView({onclose: closeViewer}); box.appendChild(LV_FULL.el);
  LV_FULL.el.focus();
  return LV_FULL.open(run, {layers, marked});
}
function closeViewer() { const box = document.getElementById("lv"); if (box) box.remove(); LV_FULL = null; }
document.addEventListener("keydown", ev => { if (LV_FULL && ev.key === "Escape") closeViewer(); });
