/* art.js: constellations, illustrated listing photos, instruments (price ruler, room drawing) and icons. */
const f1 = (v) => +(+v).toFixed(1);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fr = (v, d = 1) => new Intl.NumberFormat("fr-FR", { maximumFractionDigits: d }).format(v);
const euro = (v) => (v || v === 0 ? fr(v, 0) + " €" : "");
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

function rng(seed) {
  let h = 2166136261 >>> 0;
  for (const c of String(seed)) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619) >>> 0; }
  return () => { h ^= h << 13; h >>>= 0; h ^= h >>> 17; h ^= h << 5; h >>>= 0; return h / 4294967296; };
}

/* ---------- stars ---------- */
function star(status, x, y, r, attrs = "", title = "") {
  /* Star-chart dots: filled when met, half when probably, a ring when not said, a struck red ring when not met. */
  const t = title ? `<title>${esc(title)}</title>` : "", R = Math.max(2.4, r * 0.62), X = f1(x), Y = f1(y);
  const hit = attrs ? `<circle cx="${X}" cy="${Y}" r="${f1(R + 9)}" fill="transparent"/>` : "";
  if (status === "met") return `<g ${attrs}>${t}${hit}<circle class="s-met" cx="${X}" cy="${Y}" r="${f1(R)}"/></g>`;
  if (status === "likely") return `<g ${attrs}>${t}${hit}<circle class="s-ring-accent" cx="${X}" cy="${Y}" r="${f1(R)}"/><path class="s-half" d="M${X} ${f1(y - R)}A${f1(R)} ${f1(R)} 0 0 0 ${X} ${f1(y + R)}Z"/></g>`;
  if (status === "not_met") { const d = R * 0.7; return `<g ${attrs}>${t}${hit}<circle class="s-ring-red" cx="${X}" cy="${Y}" r="${f1(R)}"/><path class="s-no" d="M${f1(x - d)} ${f1(y + d)}L${f1(x + d)} ${f1(y - d)}"/></g>`; }
  return `<g ${attrs}>${t}${hit}<circle class="s-ring" cx="${X}" cy="${Y}" r="${f1(R)}"/></g>`;
}
/* Checklist status icons, in the same circle language. */
function starIcon(status, size = 20) {
  const c = `<svg class="st st-${status}" width="${size}" height="${size}" viewBox="0 0 20 20" aria-hidden="true">`;
  if (status === "met") return c + `<circle cx="10" cy="10" r="9" style="fill:var(--accent)"/><path d="M6 10.3 8.7 13 14.2 7.2" fill="none" style="stroke:var(--on-accent)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  if (status === "likely") return c + `<circle cx="10" cy="10" r="8.3" fill="none" style="stroke:var(--accent)" stroke-width="1.5"/><path d="M10 1.7A8.3 8.3 0 0 0 10 18.3Z" style="fill:var(--accent)"/></svg>`;
  if (status === "not_met") return c + `<circle cx="10" cy="10" r="9" style="fill:var(--red)"/><path d="M7 7l6 6M13 7l-6 6" style="stroke:var(--card)" stroke-width="1.8" stroke-linecap="round"/></svg>`;
  return c + `<circle cx="10" cy="10" r="8.3" fill="none" style="stroke:var(--ink3)" stroke-width="1.5" stroke-dasharray="2.6 2.2"/></svg>`;
}
const STATUS_WORD = { met: "met", likely: "probably met", unknown: "not said", not_met: "not met" };

/* statuses: one per requirement; the shape is seeded by the watch id, so it is the same on every listing. */
function constellation(statuses, seed, { step = 16, height = 28, night = false, labels = null, interactive = false } = {}) {
  if (!statuses.length) return "";
  const r = rng(seed || "cassiopeia"), pad = Math.max(6, step * 0.42);
  const pts = statuses.map((_, i) => [pad + i * step, pad + r() * (height - 2 * pad)]);
  const w = pad * 2 + (statuses.length - 1) * step;
  const lines = pts.slice(1).map(([x, y], i) => {
    const a = statuses[i], b = statuses[i + 1];
    const cls = a === "met" && b === "met" ? "lit" : a === "not_met" || b === "not_met" ? "broken" : "";
    return `<line class="${cls}" x1="${f1(pts[i][0])}" y1="${f1(pts[i][1])}" x2="${f1(x)}" y2="${f1(y)}"/>`;
  }).join("");
  const rad = step * 0.36;
  const stars = statuses.map((s, i) => star(s, pts[i][0], pts[i][1], rad, interactive ? `data-req="${i}"` : "", labels ? `${labels[i]}: ${STATUS_WORD[s] || s}` : "")).join("");
  const n = (s) => statuses.filter((x) => x === s).length;
  const label = `${n("met")} of ${statuses.length} requirements met` + (n("likely") ? `, ${n("likely")} probably` : "") + (n("unknown") ? `, ${n("unknown")} not said` : "") + (n("not_met") ? `, ${n("not_met")} not met` : "");
  return `<svg class="cst${night ? " night" : ""}" viewBox="0 0 ${f1(w)} ${height}" width="${f1(w)}" height="${height}" role="img" aria-label="${esc(label)}">${lines}${stars}</svg>`;
}
/* The W of Cassiopeia, projected from the five stars' J2000 positions, north up and east left as on a star chart:
   Segin (ε), Ruchbah (δ), Navi (γ), Schedar (α), Caph (β). Each dot's size follows the star's brightness.
   Navi, the middle star, carries the accent. Points are [x, y, r] in a 58 × 38 box. */
const W_PTS = [[4.4, 4.0, 1.49], [15.5, 19.3, 1.96], [29.7, 18.0, 2.5], [38.7, 34.0, 2.4], [53.6, 21.6, 2.36]];
function wPath(P) { return P.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(""); }
function brandMark(w = 58, h = 38) {
  const dots = W_PTS.map(([x, y, r], i) => i === 2 ? `<circle cx="${x}" cy="${y}" r="${r}" style="fill:var(--night-accent)"/>` : `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff"/>`).join("");
  return `<svg class="cst night" width="${w}" height="${h}" viewBox="0 0 58 38" aria-hidden="true"><path d="${wPath(W_PTS)}" fill="none" stroke="rgba(255,255,255,.32)" stroke-width="1"/>${dots}</svg>`;
}
const ICON_W = [[10.5, 18.1, 1.43], [19.3, 30.3, 1.88], [30.5, 29.2, 2.4], [37.7, 41.9, 2.3], [49.5, 32.1, 2.26]];
function appIcon(size = 38) {
  const dots = ICON_W.map(([x, y, r], i) => i === 2 ? `<circle cx="${x}" cy="${y}" r="${r + 0.5}" style="fill:var(--night-accent)"/>` : `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff"/>`).join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 60 60" aria-hidden="true"><defs><linearGradient id="ai" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--night-top)"/><stop offset="1" style="stop-color:var(--night)"/></linearGradient></defs>
    <rect width="60" height="60" rx="13" fill="url(#ai)"/><path d="${wPath(ICON_W)}" fill="none" stroke="rgba(255,255,255,.38)" stroke-width="1.1"/>${dots}</svg>`;
}
/* The opening: the five stars come out one by one, the W is drawn, then Navi lights and the name appears. */
const LAUNCH_W = [[15, 28.68, 1.61], [30.84, 50.5, 2.12], [50.93, 48.57, 2.71], [63.82, 71.32, 2.6], [85, 53.69, 2.55]];
function launchHtml() {
  const P = LAUNCH_W, k = 1.25;
  const lines = P.slice(1).map(([x, y], i) => {
    const [px, py] = P[i], len = Math.hypot(x - px, y - py).toFixed(2);
    return `<line class="ln" x1="${px}" y1="${py}" x2="${x}" y2="${y}" style="--len:${len};animation-delay:${(0.66 + i * 0.13).toFixed(2)}s"/>`;
  }).join("");
  const stars = P.map(([x, y, r], i) => `<circle class="st" cx="${x}" cy="${y}" r="${(r * k).toFixed(2)}" style="animation-delay:${(0.1 + i * 0.12).toFixed(2)}s"/>`).join("");
  const [nx, ny, nr] = P[2];
  return `${field("launch", 90, 402, 874)}<div class="lw"><svg viewBox="0 0 100 100" aria-hidden="true">
    <defs><radialGradient id="lh"><stop offset="0" style="stop-color:var(--night-accent);stop-opacity:.5"/><stop offset="1" style="stop-color:var(--night-accent);stop-opacity:0"/></radialGradient></defs>
    <circle class="halo" cx="${nx}" cy="${ny}" r="14" fill="url(#lh)"/>${lines}${stars}<circle class="navi" cx="${nx}" cy="${ny}" r="${(nr * k).toFixed(2)}" style="fill:var(--night-accent)"/></svg>
    <div class="wm">Cassiopeia</div></div>`;
}
function field(seed, n, W, H) {
  const r = rng(seed);
  let dots = "";
  for (let i = 0; i < Math.round(n * 0.45); i++) dots += `<circle cx="${f1(r() * W)}" cy="${f1(r() * H)}" r="${f1(0.45 + r() * 0.55)}" fill="#fff" opacity="${f1(0.12 + r() * 0.3)}"/>`;
  return `<svg class="field" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${dots}</svg>`;
}

/* ---------- photo placeholders (sample data) ----------
   The real app shows the portal's photos. Here each one is an out-of-focus field in that photo's colours,
   the way a photo looks while it loads, so nothing pretends to be a real picture. */
function photo(p, id) {
  const k = `p${String(id).replace(/[^a-z0-9]/gi, "")}`;
  const sky = p.sky || "#B7D0E8", wall = p.wall || "#E9E2D6", floor = p.floor || "#A98563", roof = p.roof || "#8C5A48";
  const blobs = {
    facade: [[400, 60, 520, sky], [400, 270, 250, wall], [400, 170, 190, roof], [120, 330, 170, "#5D7F4F"], [700, 360, 160, "#6E8F5C"], [400, 560, 360, "#7C9A63"], [470, 300, 70, "#4A5568"]],
    room: [[400, 230, 420, wall], [300, 200, 130, shade(sky, 30)], [400, 600, 380, floor], [610, 400, 120, shade(floor, -45)], [120, 120, 200, shade(wall, -8)]],
    garage: [[400, 220, 420, wall], [400, 120, 220, shade(wall, 12)], [400, 600, 360, floor], [640, 430, 110, "#5B6270"]],
    barn: [[400, 220, 400, shade(wall, -10)], [640, 330, 130, "#F1DFB2"], [300, 160, 200, p.wood || "#6B4E36"], [400, 620, 380, floor]],
    loft: [[400, 200, 380, shade(sky, 20)], [400, 220, 240, p.metal ? shade(p.metal, 40) : "#66707F"], [400, 610, 380, floor], [380, 450, 120, "#7B4F3A"]],
    balcony: [[400, 100, 520, sky], [400, 330, 260, shade(sky, -38)], [400, 560, 340, "#C2BCB2"], [650, 380, 90, "#5F8F5A"]],
    terrace: [[400, 80, 520, sky], [200, 330, 200, "#6E9B5E"], [620, 320, 220, "#5F8B53"], [400, 590, 360, "#B8946A"]],
  }[p.kind] || [[400, 280, 480, wall]];
  return `<svg viewBox="0 0 800 560" preserveAspectRatio="xMidYMid slice" role="img" aria-label="${esc(p.alt || "Listing photo")}"><defs>
    <filter id="${k}b" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="58"/></filter>
    <linearGradient id="${k}g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${shade(blobs[0][3], 6)}"/><stop offset="1" stop-color="${shade(blobs[blobs.length - 1][3], -6)}"/></linearGradient>
    <radialGradient id="${k}v" cx=".5" cy=".45" r=".75"><stop offset=".6" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".22"/></radialGradient></defs>
    <rect width="800" height="560" fill="url(#${k}g)"/><g filter="url(#${k}b)">${blobs.map(([x, y, r, c]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`).join("")}</g>
    <rect width="800" height="560" fill="url(#${k}v)"/></svg>`;
}
function shade(hex, pct) {
  const n = parseInt(hex.slice(1), 16);
  const f = (c) => Math.max(0, Math.min(255, Math.round(c + (pct / 100) * (pct > 0 ? 255 - c : c))));
  const r = f(n >> 16), gg = f((n >> 8) & 255), b = f(n & 255);
  return "#" + ((r << 16) | (gg << 8) | b).toString(16).padStart(6, "0");
}

/* ---------- instruments ---------- */
function ruler(m) {
  const vals = [m.price_m2, m.median_m2, m.low_m2, m.high_m2].filter((v) => typeof v === "number");
  if (vals.length < 2) return "";
  const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || hi * 0.2;
  const a = lo - span * 0.2, b = hi + span * 0.2, W = 340, x = (v) => 16 + ((v - a) / (b - a)) * (W - 32);
  const unit = m.kind === "rent" ? 1 : 0, v = (n) => `${fr(n, unit)} €`;
  const clamp = (px, half) => Math.min(W - half, Math.max(half, px));
  const mx = x(m.median_m2), px = x(m.price_m2);
  let band = "";
  if (m.low_m2 != null && m.high_m2 != null) {
    band = `<line class="band" x1="${f1(x(m.low_m2))}" y1="34" x2="${f1(x(m.high_m2))}" y2="34"/>`;
    for (const end of [m.low_m2, m.high_m2]) if (Math.abs(x(end) - mx) > 72) band += `<text x="${f1(clamp(x(end), 26))}" y="58" text-anchor="middle">${v(end)}</text>`;
  }
  return `<svg class="instrument" viewBox="0 0 ${W} 64" role="img" aria-label="${esc(`${v(m.price_m2)} per m² here, median ${v(m.median_m2)}`)}">
    <line class="track" x1="8" y1="34" x2="${W - 8}" y2="34"/>${band}
    <line class="median" x1="${f1(mx)}" y1="25" x2="${f1(mx)}" y2="43"/>
    <text x="${f1(clamp(mx, 50))}" y="58" text-anchor="middle">median ${v(m.median_m2)}</text>
    <path class="marker" d="M${f1(px)} 26L${f1(px + 7)} 34L${f1(px)} 42L${f1(px - 7)} 34Z"/>
    <text class="strong-label" x="${f1(clamp(px, 58))}" y="17" text-anchor="middle">${v(m.price_m2)}/m² here</text></svg>`;
}
function fitDrawing(s, fit) {
  const name = fit.name || "object";
  if (!s || !s.m2) return `<p class="sentence">No room size in the listing, so Cassiopeia can't tell if the ${esc(name)} fits.</p>`;
  const known = !!(s.length && s.width);
  const L = known ? Math.max(s.length, s.width) : Math.sqrt(s.m2 * 1.6), Wd = known ? Math.min(s.length, s.width) : s.m2 / L;
  const al = fit.area_length_m || fit.length_m, aw = fit.area_width_m || fit.width_m;
  const k = 220 / Math.max(L, al), ox = 54, oy = 26, cw = Math.max(L, al) * k, ch = Math.max(Wd, aw) * k, cx = ox + cw / 2, cy = oy + ch / 2;
  const box = (l, w, cls) => `<rect class="${cls}" x="${f1(cx - (l * k) / 2)}" y="${f1(cy - (w * k) / 2)}" width="${f1(l * k)}" height="${f1(w * k)}" rx="${cls === "obj" ? 1.5 : 0}"/>`;
  const rx0 = cx - (L * k) / 2, rx1 = cx + (L * k) / 2, ry0 = cy - (Wd * k) / 2, ry1 = cy + (Wd * k) / 2;
  const dims = known ? `<line class="dim" x1="${f1(rx0)}" y1="12" x2="${f1(rx1)}" y2="12"/><line class="dim" x1="${f1(rx0)}" y1="8" x2="${f1(rx0)}" y2="16"/><line class="dim" x1="${f1(rx1)}" y1="8" x2="${f1(rx1)}" y2="16"/>
      <text x="${f1(cx)}" y="8" text-anchor="middle">${fr(L)} m</text>
      <line class="dim" x1="${f1(rx0 - 10)}" y1="${f1(ry0)}" x2="${f1(rx0 - 10)}" y2="${f1(ry1)}"/><line class="dim" x1="${f1(rx0 - 14)}" y1="${f1(ry0)}" x2="${f1(rx0 - 6)}" y2="${f1(ry0)}"/><line class="dim" x1="${f1(rx0 - 14)}" y1="${f1(ry1)}" x2="${f1(rx0 - 6)}" y2="${f1(ry1)}"/>
      <text x="${f1(rx0 - 16)}" y="${f1(cy + 4)}" text-anchor="end">${fr(Wd)} m</text>` : "";
  const fits = known ? L >= al && Wd >= aw : s.m2 >= al * aw;
  const needs = `the ${name} needs ${fr(al)} × ${fr(aw)} m`;
  const verdict = known ? (fits ? `Big enough: ${needs}.` : `Too small: ${needs}.`) : fits ? `Enough floor area if the shape allows: ${needs}. The dashed outline is a guess.` : `Too small: ${needs}.`;
  const head = `<strong>${esc(cap(s.label || "Largest space"))} ${esc(fr(s.m2))} m²</strong>${known ? `, ${fr(L)} × ${fr(Wd)} m` : ""}${s.ceiling ? `, ceiling ${esc(fr(s.ceiling, 2))} m` : ""}`;
  return `<p class="sentence">${head}. ${esc(verdict)}</p>
    <svg class="instrument" viewBox="0 0 ${f1(ox + cw + 8)} ${f1(oy + ch + 8)}" role="img" aria-label="${esc(verdict)}">${dims}${box(al, aw, "zone")}${box(L, Wd, "room" + (known ? "" : " guess"))}${box(fit.length_m, fit.width_m, "obj")}</svg>`;
}

/* ---------- icons (SF Symbols-like, drawn for this prototype) ---------- */
const I = {
  back: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4.5 7.5 12 15 19.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  chev: `<svg class="chev" width="10" height="16" viewBox="0 0 10 16" aria-hidden="true"><path d="M2 2l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  plus: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>`,
  x: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>`,
  bookmark: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 3.5h11v17L12 16.6 6.5 20.5z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>`,
  bookmarkFill: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 3.5h11v17L12 16.6 6.5 20.5z" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>`,
  more: `<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><g fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></g></svg>`,
  sparkle: `<svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5c.6 4.8 3 7.6 8.5 9.5-5.5 1.9-7.9 4.7-8.5 9.5-.6-4.8-3-7.6-8.5-9.5C9 10.1 11.4 7.3 12 2.5z" fill="currentColor"/><path d="M19.5 2.8c.2 1.5.9 2.3 2.5 2.9-1.6.6-2.3 1.4-2.5 2.9-.2-1.5-.9-2.3-2.5-2.9 1.6-.6 2.3-1.4 2.5-2.9z" fill="currentColor" opacity=".7"/></svg>`,
  up: `<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  listings: `<svg viewBox="0 0 28 28" aria-hidden="true"><path d="M5 19 10 13 14 15.5 19 9 23 10.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" opacity=".6"/><g fill="currentColor"><circle cx="5" cy="19" r="2"/><circle cx="10" cy="13" r="2"/><circle cx="14" cy="15.5" r="2"/><circle cx="19" cy="9" r="2.2"/><circle cx="23" cy="10.5" r="2.4"/></g></svg>`,
  watches: `<svg viewBox="0 0 28 28" aria-hidden="true"><path d="M14 3.5c.7 5 3.3 7.6 8.5 8.5-5.2.9-7.8 3.5-8.5 8.5-.7-5-3.3-7.6-8.5-8.5 5.2-.9 7.8-3.5 8.5-8.5z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="22" cy="21.5" r="2" fill="currentColor"/><circle cx="6" cy="22.5" r="1.5" fill="currentColor"/></svg>`,
  you: `<svg viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="10" r="4.6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M5.5 23.5c1.2-4.6 4.4-6.8 8.5-6.8s7.3 2.2 8.5 6.8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`,
  car: `<svg width="22" height="22" viewBox="0 0 20 20" aria-hidden="true"><path d="M4 11.5 5.6 7.4A2 2 0 0 1 7.5 6h5a2 2 0 0 1 1.9 1.4L16 11.5V15h-2v-1.5H6V15H4z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><circle cx="7" cy="11.6" r="1" fill="currentColor"/><circle cx="13" cy="11.6" r="1" fill="currentColor"/></svg>`,
  walk: `<svg width="22" height="22" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10.5" cy="3.8" r="1.7" fill="currentColor"/><path d="M9.6 7 7.5 11l2.4 1.4V17M9.6 7l2.4 2.6 2.4.6M9.9 12.4 12.5 17M7.5 11 6 9.8" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  house: `<svg class="icon" viewBox="0 0 28 28" aria-hidden="true"><path d="M5 13 14 5l9 8M7 11.5V23h14V11.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 23v-6h4v6" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>`,
  flat: `<svg class="icon" viewBox="0 0 28 28" aria-hidden="true"><rect x="7" y="4" width="14" height="20" rx="1" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M11 9h2M15 9h2M11 13h2M15 13h2M11 17h2M15 17h2M13 24v-3h2v3" stroke="currentColor" stroke-width="1.6"/></svg>`,
  lock: `<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="10" rx="2" fill="currentColor"/><path d="M8 10V7a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="2"/></svg>`,
  signal: `<svg width="18" height="12" viewBox="0 0 18 12" aria-hidden="true"><g fill="currentColor"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></g></svg>`,
  wifi: `<svg width="16" height="12" viewBox="0 0 16 12" aria-hidden="true"><path d="M8 11.5 5.6 9a3.4 3.4 0 0 1 4.8 0zM3.4 6.8a6.5 6.5 0 0 1 9.2 0l-1.4 1.4a4.5 4.5 0 0 0-6.4 0zM1 4.4a9.9 9.9 0 0 1 14 0l-1.4 1.4a7.9 7.9 0 0 0-11.2 0z" fill="currentColor"/></svg>`,
  battery: `<svg width="27" height="13" viewBox="0 0 27 13" aria-hidden="true"><rect x=".5" y=".5" width="23" height="12" rx="3.5" fill="none" stroke="currentColor" opacity=".4"/><rect x="2" y="2" width="20" height="9" rx="2" fill="currentColor"/><path d="M25 4.5v4a2 2 0 0 0 0-4z" fill="currentColor" opacity=".45"/></svg>`,
};

/* The colour signatures: id, name, and the two colours that show it best. */
const PALETTES = [
  { id: "verdigris", name: "Verdigris", night: "#0D2A2F", accent: "#5FC9B5", note: "Petrol night and the patina of Paris roofs and brass telescopes." },
  { id: "sapphire", name: "Sapphire", night: "#142E6B", accent: "#9DBDFF", note: "One blue, like a star atlas." },
  { id: "amber", name: "Amber", night: "#0E1A33", accent: "#E3A21A", note: "The first look: navy and amber." },
];
function swatch(p, size = 52) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 52 52" aria-hidden="true"><circle cx="26" cy="26" r="26" fill="${p.night}"/>
    <path d="M13 32 24 22 33 27 40 17" fill="none" stroke="${p.accent}" stroke-opacity=".55" stroke-width="1.2"/>
    <circle cx="13" cy="32" r="2.6" fill="${p.accent}"/><circle cx="24" cy="22" r="2.6" fill="${p.accent}"/><circle cx="33" cy="27" r="2.6" fill="${p.night}" stroke="#fff" stroke-opacity=".8" stroke-width="1.2"/><circle cx="40" cy="17" r="3.2" fill="${p.accent}"/></svg>`;
}
