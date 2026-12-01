/* app.js: the Cassiopeia iPhone prototype. */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const clone = (o) => JSON.parse(JSON.stringify(o));
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const ROOT = document.documentElement;
const APP = document.getElementById("app");
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ======================================================================================
   State, saved in this browser only
   ====================================================================================== */
const KEY = "cassiopeia-proto-v1";
function loadSaved() { try { return JSON.parse(localStorage.getItem(KEY) || localStorage.getItem("lynx-proto-v1") || "null"); } catch (e) { return null; } }
function seedListings() { const now = Date.now(); return SEED_LISTINGS.map((l) => ({ ...clone(l), firstSeen: now - l.minutesAgo * 60000 })); }
const saved = loadSaved();
const S = {
  watches: saved?.watches || clone(SEED_WATCHES),
  listings: saved?.listings || seedListings(),
  profile: saved?.profile ?? SEED_PROFILE,
  places: saved?.places || clone(SEED_PLACES),
  settings: saved?.settings || { appearance: "system", palette: "verdigris", strong: true, rentFirst: true, drops: true, quiet: false },
  pushed: saved?.pushed || false,
  tab: "listings", filter: { watch: "", status: "new", sort: "score", weak: false },
  ask: [], sample: null, claude: "checking", scale: 1, busy: false,
};
function persist() {
  try { localStorage.setItem(KEY, JSON.stringify({ watches: S.watches, listings: S.listings, profile: S.profile, places: S.places, settings: S.settings, pushed: S.pushed })); } catch (e) { /* private mode: keep it in memory */ }
}
const watchById = (id) => S.watches.find((w) => w.id === id);
const listingById = (id) => S.listings.find((l) => l.id === id);

/* ======================================================================================
   Scores: the same rules as the Cassiopeia server
   ====================================================================================== */
const WEIGHT = { met: 1, likely: 0.7, unknown: 0.4, not_met: 0 };
const VERDICT = { strong: "Strong match", possible: "Possible match", unlikely: "Weak match", unknown: "Not enough info" };
function matchFor(l) {
  const w = watchById(l.watch);
  if (!w) return null;
  const items = w.requirements.map((r) => ({ ...r, ...((l.checks || {})[r.id] || { s: "unknown", q: "", note: "" }) }));
  if (!items.length) return { watch: w, score: 70, verdict: "possible", met: 0, total: 0, items };
  let num = 0, den = 0;
  for (const it of items) { const wt = it.nice ? 0.5 : 1; num += wt * (WEIGHT[it.s] ?? 0.4); den += wt; }
  let score = Math.round((100 * num) / den), verdict;
  const musts = items.some((i) => !i.nice) ? items.filter((i) => !i.nice) : items;
  if (musts.some((i) => i.s === "not_met")) { score = Math.min(score, 40); verdict = "unlikely"; }
  else if (score >= 75) verdict = "strong";
  else if (score >= 55) verdict = "possible";
  else verdict = 2 * musts.filter((i) => i.s === "unknown").length >= musts.length ? "unknown" : "unlikely";
  return { watch: w, score, verdict, met: items.filter((i) => i.s === "met").length, total: items.length, items };
}
function fold(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim(); }
function quoteFound(quote, text) {
  const q = fold(quote).replace(/[^a-z0-9 ]/g, ""), t = fold(text).replace(/[^a-z0-9 ]/g, "");
  if (q.length < 6) return false;
  if (t.includes(q.slice(0, 40))) return true;
  const words = q.match(/[a-z0-9]{4,}/g) || [];
  return words.length > 0 && words.filter((w) => t.includes(w)).length / words.length >= 0.8;
}
function verified(status, quote, text) {
  /* A verdict whose quote isn't in the listing drops a level, as on the server. */
  if (status === "unknown" || quoteFound(quote, text)) return { s: status, q: quote || "", note: "" };
  return { s: { met: "likely", likely: "unknown", not_met: "unknown" }[status] || "unknown", q: quote || "", note: quote ? "Quote not found in the listing" : "" };
}

/* ======================================================================================
   Words
   ====================================================================================== */
const ordinal = (n) => n + (n % 10 === 1 && n % 100 !== 11 ? "st" : n % 10 === 2 && n % 100 !== 12 ? "nd" : n % 10 === 3 && n % 100 !== 13 ? "rd" : "th");
function whatLine(l, long = false) {
  const parts = [cap(TYPES[l.type] || "home") + (l.surface ? ` ${fr(l.surface)} m²` : "")];
  if (l.rooms) parts.push(`${l.rooms} room${l.rooms > 1 ? "s" : ""}`);
  if (long && l.land) parts.push(`land ${fr(l.land, 0)} m²`);
  if (long && l.transaction === "rent" && l.floor != null) parts.push(l.floor === 0 ? "ground floor" : `${ordinal(l.floor)} floor`);
  return parts.join(", ");
}
function ago(t) {
  const min = Math.max(0, Math.round((Date.now() - t) / 60000));
  const text = min < 1 ? "just now" : min < 60 ? `${min} min ago` : min < 48 * 60 ? `${Math.round(min / 60)} h ago` : `${Math.round(min / 1440)} days ago`;
  return { text, fresh: min < 180 };
}
function monthly(l) { return l.transaction === "rent" && !l.charges_included && l.charges ? l.price + l.charges : l.price; }
function marketShort(m) {
  if (!m) return "";
  const d = Math.round((m.price_m2 / m.median_m2 - 1) * 100);
  if (Math.abs(d) < 3) return m.kind === "rent" ? "usual rent for the town" : "in line with local prices";
  return m.kind === "rent" ? `rent ${Math.abs(d)}% ${d < 0 ? "under" : "above"} the usual` : `${Math.abs(d)}% ${d < 0 ? "under" : "above"} the local median`;
}
const MODE = { car: "by car", walk: "on foot" };
const shownTrips = (trips) => (trips || []).filter((t) => !(t.mode === "walk" && t.minutes > 60));
function travelShort(trips) { const t = shownTrips(trips)[0]; return t ? `${t.approx ? "~" : ""}${t.minutes} min to ${t.place}` : ""; }
function watchSentence(w) {
  const kinds = (w.types || []).map((t) => TYPES[t] || t);
  const what = kinds.length ? kinds.join(" or ") : "home";
  let s = `${w.transaction === "rent" ? "Renting" : "Buying"} ${/^[aeiou]/i.test(what) ? "an" : "a"} ${what}`;
  if (w.min_surface) s += ` of ${fr(w.min_surface)} m² or more`;
  if (w.max_price) s += `, up to ${euro(w.max_price)}${w.transaction === "rent" ? " a month" : ""}`;
  if (w.center && w.radius_km) s += `, within ${fr(w.radius_km)} km of ${w.center}`;
  return s + ".";
}

/* ======================================================================================
   Pages and navigation
   ====================================================================================== */
const TABS = ["listings", "ask", "watches", "you"];
const stacks = { listings: [], ask: [], watches: [], you: [] };
const view = (tab) => $(`.tab-view[data-tab="${tab}"]`, APP);
const top = (tab = S.tab) => stacks[tab][stacks[tab].length - 1];

function navHtml(p) {
  const back = p.depth ? `<button class="circle" data-act="back" aria-label="Back">${I.back}</button>` : "";
  return `<header class="nav${p.navSolid ? " solid" : ""}${p.navDark ? " on-dark" : ""}"><div class="bar-bg"></div><div class="nav-lead">${back}</div>
    <div class="nav-title">${esc(p.title || "")}</div><div class="nav-trail">${p.trail ? p.trail() : ""}</div></header>`;
}
function makePage(p) {
  const el = document.createElement("section");
  el.className = "page" + (p.noTabbar ? " no-tabbar" : "");
  el.innerHTML = `<div class="scroller">${p.render()}</div><div class="edge-fade" aria-hidden="true"></div>${navHtml(p)}<div class="ov">${p.overlay ? p.overlay() : ""}</div><div class="shade"></div>${p.depth ? '<div class="edge" aria-hidden="true"></div>' : ""}`;
  p.el = el;
  const sc = $(".scroller", el);
  sc.addEventListener("scroll", () => onScroll(p), { passive: true });
  if (p.depth) wireEdge(p);
  p.mounted && p.mounted(el);
  return el;
}
function onScroll(p) {
  const sc = $(".scroller", p.el), nav = $(".nav", p.el);
  const solid = sc.scrollTop > (p.solidAt ?? 44);
  nav.classList.toggle("solid", solid || !!p.navSolid);
  if (p.navDark) nav.classList.toggle("on-dark", !solid);
  if (p === top()) APP.classList.toggle("status-light", !!p.statusLight && !solid);
}
function refresh(p) {
  if (!p || !p.el) return;
  const sc = $(".scroller", p.el), y = sc.scrollTop;
  sc.innerHTML = p.render();
  sc.scrollTop = y;
  const nav = $(".nav", p.el), solid = nav.classList.contains("solid");
  nav.outerHTML = navHtml(p);
  $(".nav", p.el).classList.toggle("solid", solid || !!p.navSolid);
  if (p.navDark) $(".nav", p.el).classList.toggle("on-dark", !solid);
  $(".ov", p.el).innerHTML = p.overlay ? p.overlay() : "";
  p.mounted && p.mounted(p.el);
}
function refreshAll() { for (const t of TABS) stacks[t].forEach(refresh); chrome(); }
function chrome() {
  const p = top();
  APP.classList.toggle("hide-tabbar", !!(p && p.noTabbar));
  const sc = p && $(".scroller", p.el);
  const solid = sc && sc.scrollTop > (p.solidAt ?? 44);
  APP.classList.toggle("status-light", !!(p && p.statusLight && !solid));
  $$(".tabbar button, .ask-orb", APP).forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === S.tab)));
}
function settle(el, transform) {
  if (REDUCED) { el.style.transform = transform; return; }
  el.classList.add("anim");
  el.style.transform = transform;
  setTimeout(() => el.classList.remove("anim"), 360);
}
function push(p) {
  const tab = S.tab, st = stacks[tab], prev = top(tab);
  p.depth = st.length;
  const el = makePage(p);
  el.style.transform = REDUCED ? "" : "translateX(100%)";
  view(tab).append(el);
  st.push(p);
  el.getBoundingClientRect();
  settle(el, "translateX(0)");
  if (prev) { prev.el.classList.add("under"); settle(prev.el, "translateX(-28%)"); }
  chrome();
  setTimeout(() => { const f = $(".nav [data-act=back]", el); if (f) f.focus({ preventScroll: true }); }, 380);
}
function pop() {
  const st = stacks[S.tab];
  if (st.length < 2) return;
  const p = st.pop(), prev = top();
  settle(p.el, "translateX(100%)");
  prev.el.classList.remove("under");
  settle(prev.el, "translateX(0)");
  setTimeout(() => p.el.remove(), REDUCED ? 0 : 360);
  refresh(prev);
  chrome();
}
function popToRoot(tab = S.tab) {
  const st = stacks[tab];
  while (st.length > 1) st.pop().el.remove();
  st[0].el.classList.remove("under");
  st[0].el.style.transform = "";
  refresh(st[0]);
}
function selectTab(t) {
  if (t === S.tab) { if (stacks[t].length > 1) { const prev = S.tab; popToRoot(t); S.tab = prev; } else $(".scroller", stacks[t][0].el).scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); chrome(); return; }
  S.tab = t;
  APP.dataset.tab = t;
  clearTimeout(toastTimer);
  $(".toast", APP).classList.remove("on");
  TABS.forEach((x) => { view(x).hidden = x !== t; });
  refresh(top(t));
  chrome();
}
function wireEdge(p) {
  const edge = $(".edge", p.el);
  let x0 = 0, dx = 0, active = false;
  edge.addEventListener("pointerdown", (e) => { active = true; x0 = e.clientX; dx = 0; edge.setPointerCapture(e.pointerId); });
  edge.addEventListener("pointermove", (e) => {
    if (!active) return;
    dx = Math.max(0, (e.clientX - x0) / S.scale);
    const W = APP.clientWidth, prev = stacks[S.tab][stacks[S.tab].length - 2];
    p.el.style.transform = `translateX(${dx}px)`;
    if (prev) prev.el.style.transform = `translateX(${-28 + (dx / W) * 28}%)`;
  });
  const end = () => {
    if (!active) return;
    active = false;
    const W = APP.clientWidth, prev = stacks[S.tab][stacks[S.tab].length - 2];
    if (dx > W * 0.33) pop();
    else { settle(p.el, "translateX(0)"); if (prev) settle(prev.el, "translateX(-28%)"); }
  };
  edge.addEventListener("pointerup", end);
  edge.addEventListener("pointercancel", end);
}

/* ======================================================================================
   Listings
   ====================================================================================== */
function visible() {
  const f = S.filter;
  const out = S.listings.filter((l) => (!f.watch || l.watch === f.watch) && l.status === f.status)
    .map((l) => ({ l, m: matchFor(l) })).filter((x) => x.m && (f.weak || x.m.verdict !== "unlikely"));
  const by = { score: (a, b) => b.m.score - a.m.score, new: (a, b) => b.l.firstSeen - a.l.firstSeen, price: (a, b) => monthly(a.l) - monthly(b.l) }[f.sort];
  return out.sort(by);
}
function counts() {
  const f = S.filter, c = { new: 0, interesting: 0, visited: 0, rejected: 0, weak: 0 };
  for (const l of S.listings) {
    if (f.watch && l.watch !== f.watch) continue;
    const m = matchFor(l);
    if (!m) continue;
    if (m.verdict === "unlikely") { if (l.status === f.status) c.weak++; if (!f.weak) continue; }
    c[l.status]++;
  }
  return c;
}
function toReview(watchId) {
  return S.listings.filter((l) => l.status === "new" && (!watchId || l.watch === watchId)).filter((l) => { const m = matchFor(l); return m && m.verdict !== "unlikely"; }).length;
}
function bestFor(w) {
  let best = null;
  for (const l of S.listings) {
    if (l.watch !== w.id || (l.status !== "new" && l.status !== "interesting")) continue;
    const m = matchFor(l);
    if (m && (!best || m.score > best.score)) best = m;
  }
  return best;
}
function skyHtml() {
  const items = [{ id: "", name: "All watches" }, ...S.watches];
  return items.map((w) => {
    const n = toReview(w.id);
    let art = brandMark(), aria = `${w.name}, ${n ? `${n} to review` : "nothing new"}`;
    if (w.id) {
      const best = bestFor(w);
      const sts = best ? best.items.map((i) => i.s) : w.requirements.map(() => "unknown");
      art = constellation(sts, w.id, { step: 22, height: 40, night: true, labels: w.requirements.map((r) => r.text) });
      if (best) aria += `. Best candidate meets ${best.met} of ${best.total}`;
    }
    return `<button class="sky-item" data-act="watch" data-id="${esc(w.id)}" aria-pressed="${S.filter.watch === w.id}" aria-label="${esc(aria)}">${art}<span class="sky-name">${esc(w.name)}</span><span class="sky-count${n ? " hot" : ""}" aria-hidden="true">${n ? `${n} to review` : "Nothing new"}</span></button>`;
  }).join("");
}
function rowHtml({ l, m }) {
  const isNew = l.status === "new" && !l.seen;
  const seen = ago(l.firstSeen);
  const pieces = [marketShort(l.market), travelShort(l.commute)].filter(Boolean).map((t, i) => esc(i ? t : cap(t)));
  pieces.push(`<span class="${seen.fresh ? "fresh" : ""}">${esc(pieces.length ? seen.text : cap(seen.text))}</span>`);
  const thumb = l.photos && l.photos.length ? photo(l.photos[0], l.id + "t") : (l.type === "appartement" ? I.flat : I.house);
  const price = `${esc(euro(monthly(l)))}${l.transaction === "rent" ? ` <small>a month</small>` : ""}`;
  const acts = l.status === "interesting" ? ["Back to review", "Reject"] : l.status === "new" ? ["Shortlist", "Reject"] : ["Shortlist", l.status === "rejected" ? "Back to review" : "Reject"];
  return `<div class="swipe" data-id="${esc(l.id)}">
    <div class="act left" aria-hidden="true">${I.bookmarkFill}<span>${acts[0]}</span></div><div class="act right" aria-hidden="true"><span>${acts[1]}</span>${I.x}</div>
    <button class="row" data-act="open" data-id="${esc(l.id)}" aria-label="${esc(`${isNew ? "New. " : ""}${whatLine(l)} in ${l.town}, ${euro(monthly(l))}, match ${m.score}`)}">
      <span class="thumb-wrap">${isNew ? '<span class="newdot"></span>' : ""}<span class="thumb">${thumb}</span></span>
      <span class="row-main">
        <span class="row-top">${constellation(m.items.map((i) => i.s), l.watch, { step: 14, height: 24 })}<span class="row-score${m.verdict === "unlikely" ? " weak" : ""}">${m.score}</span><span class="row-price">${price}</span></span>
        ${!S.filter.watch ? `<span class="row-watch">${esc(m.watch.name)}</span>` : ""}
        <span class="row-what">${esc(whatLine(l))} in ${esc(l.town)}</span>
        <span class="row-meta">${pieces.join(", ")}</span>
      </span>
    </button></div>`;
}
function emptyHtml(c) {
  const total = c.new + c.interesting + c.visited + c.rejected;
  const t = !total ? ["No listings yet.", "They arrive with your portal alert emails. Found one elsewhere? Tap + to add it."] : {
    new: ["Nothing left to review.", "Good matches reach your phone as they come in."],
    interesting: ["Nothing shortlisted yet.", "Swipe a listing to the right to shortlist it."],
    visited: ["No visits logged.", "Mark a listing as visited from its ⋯ menu."],
    rejected: ["Nothing rejected.", "Swipe a listing to the left to reject it. Your note helps with the next ones."],
  }[S.filter.status];
  return `<div class="empty"><strong>${esc(t[0])}</strong>${esc(t[1])}</div>`;
}
const SORT_LABEL = { score: "Best match", new: "Newest", price: "Cheapest" };
const listingsRoot = {
  key: "listings", statusLight: true, navDark: true, solidAt: 150, title: "Cassiopeia",
  render() {
    const c = counts(), rows = visible(), w = watchById(S.filter.watch);
    const tabs = [["new", "To review"], ["interesting", "Shortlist"], ["visited", "Visited"], ["rejected", "Rejected"]];
    return `<div class="sky on-dark">${field("sky", 70, 420, 220)}
        <div class="sky-top"><div class="wordmark">${brandMark(40, 26)}Cassiopeia</div><button class="circle" data-act="add" aria-label="Add a listing">${I.plus}</button></div>
        <nav class="sky-map" aria-label="Your watches">${skyHtml()}</nav></div>
      ${w ? `<p class="subtitle" style="margin-top:14px">${esc(watchSentence(w))}</p>` : ""}
      <div class="seg" role="tablist" aria-label="Status">${tabs.map(([v, t]) => `<button role="tab" data-act="status" data-v="${v}" aria-pressed="${S.filter.status === v}">${t}${c[v] ? `<span class="n">${c[v]}</span>` : ""}</button>`).join("")}</div>
      <div class="list-head"><span>${rows.length ? `${rows.length} listing${rows.length > 1 ? "s" : ""}` : ""}</span><button class="link" data-act="sort" aria-haspopup="menu">${SORT_LABEL[S.filter.sort]}</button></div>
      ${rows.length ? `<div class="rows">${rows.map(rowHtml).join("")}</div>` : emptyHtml(c)}
      ${c.weak || S.filter.weak ? `<button class="more" data-act="weak">${S.filter.weak ? "Hide weaker matches" : `Show ${c.weak} weaker match${c.weak > 1 ? "es" : ""}`}</button>` : ""}`;
  },
};

/* ---------- one listing ---------- */
function checklistHtml(m, l) {
  const partial = l.text_source === "alert" ? `<p class="partial">Only the alert email could be read. Paste the description to check the rest.</p>` : "";
  return partial + `<ul class="checklist">${m.items.map((it, i) => {
    const proof = !it.q ? "" : /^photo:/i.test(it.q) ? `<span class="note">From the photos: ${esc(it.q.replace(/^photo:\s*/i, ""))}</span>` : `<q lang="fr">${esc(it.q)}</q>`;
    return `<li id="req-${i}">${starIcon(it.s)}<div><span class="sr">${esc(cap(STATUS_WORD[it.s]))}: </span>${esc(it.text)}${it.nice ? ` <span class="nice">(nice to have)</span>` : ""}${proof}${it.note ? `<span class="note">${esc(it.note)}</span>` : ""}</div></li>`;
  }).join("")}</ul>`;
}
function priceHtml(m) {
  const d = Math.round((m.price_m2 / m.median_m2 - 1) * 100), level = Math.abs(d) < 3 ? "In line with" : `${Math.abs(d)}% ${d < 0 ? "under" : "above"}`;
  const cls = d <= -3 ? "good" : d >= 10 ? "bad" : "";
  if (m.kind === "rent") return `<p class="sentence"><strong class="${cls}">${level}</strong> the usual rent per m² for this kind of home in town.</p>${ruler(m)}<p class="foot">Usual ${fr(m.median_m2)} €/m², charges included, from the government rent map. The bar shows its usual range.</p>`;
  const since = m.since ? new Date(m.since + "-01T00:00:00").toLocaleDateString("en-GB", { month: "long", year: "numeric" }) : "";
  return `<p class="sentence"><strong class="${cls}">${level}</strong> the median price per m² in town.</p>${ruler(m)}<p class="foot">Median of ${m.n} recorded sales of the same kind of home in town${since ? ` since ${since}` : ""} (DVF). The bar spans the middle half of them.</p>`;
}
function tripsHtml(trips) {
  const list = shownTrips(trips);
  if (!list.length) return "";
  return `<ul class="trips">${list.map((t) => `<li>${I[t.mode] || ""}<span>${esc(t.place)}, ${MODE[t.mode]}</span><span class="t">${t.approx ? "~" : ""}${t.minutes} min, ${fr(t.km)} km</span></li>`).join("")}</ul>${list.some((t) => t.approx) ? `<p class="foot">From the town centre: the listing doesn't give its exact address.</p>` : ""}`;
}
const points = (cls, items) => (items && items.length ? `<ul class="points ${cls}">${items.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : "");
const sec = (title, html) => (html ? `<section class="sec"><h3>${esc(title)}</h3>${html}</section>` : "");
function detailPage(id) {
  return {
    key: "listing:" + id, statusLight: true, noTabbar: true, solidAt: 240, navDark: true,
    get title() { const l = listingById(id); return l ? whatLine(l) : ""; },
    trail: () => `<button class="circle" data-act="more" data-id="${esc(id)}" aria-label="More actions" aria-haspopup="menu">${I.more}</button>`,
    render() {
      const l = listingById(id);
      if (!l) return `<p class="empty">This listing is gone.</p>`;
      const m = matchFor(l), w = m && m.watch, rent = l.transaction === "rent";
      const photos = l.photos || [];
      const gallery = photos.length
        ? `<div class="photos"><div class="strip" data-strip>${photos.map((p, i) => `<div>${photo(p, l.id + i)}</div>`).join("")}</div><div class="veil"></div>${photos.length > 1 ? `<div class="dots">${photos.map((_, i) => `<i class="${i ? "" : "on"}"></i>`).join("")}</div>` : ""}</div>`
        : `<div class="photos sky-fallback">${field(l.id, 60, 400, 330)}${m ? constellation(m.items.map((i) => i.s), l.watch, { step: 30, height: 54, night: true }) : ""}</div>`;
      const seen = ago(l.firstSeen);
      const priceNote = rent ? (l.charges_included ? "a month, charges included" : l.charges ? `a month + ${euro(l.charges)} charges` : "a month") : l.was ? `was ${euro(l.was)}` : "";
      const statusWord = { interesting: "Shortlisted", visited: "Visited", rejected: "Rejected" }[l.status];
      const tags = [statusWord ? `<span class="tag status">${statusWord}</span>` : "", rent && l.deposit ? `<span class="tag">Deposit ${euro(l.deposit)}</span>` : "", l.energy ? `<span class="tag">Energy ${esc(l.energy)}</span>` : "", l.land && !rent ? `<span class="tag">Land ${fr(l.land, 0)} m²</span>` : ""].join("");
      return `${gallery}<div class="d-body">
        <div class="d-head"><h2 class="d-what">${esc(whatLine(l, true))}</h2>
          <p class="d-where">${esc(l.town)}${l.postcode ? ` (${esc(l.postcode)})` : ""}, seen ${esc(seen.text)} on ${esc(PORTALS[l.source] || l.source)}</p>
          <p class="d-price">${esc(euro(l.price))}${priceNote ? `<small>${esc(priceNote)}</small>` : ""}</p>${tags ? `<div class="tags">${tags}</div>` : ""}</div>
        ${l.note ? `<p class="note-mine">Your note: ${esc(l.note)}</p>` : ""}
        ${m ? `<div class="match">${constellation(m.items.map((i) => i.s), l.watch, { step: 30, height: 54, labels: m.items.map((i) => i.text), interactive: true })}
          <div><p class="score">${m.score}<small>${VERDICT[m.verdict]}, ${m.met} of ${m.total} met</small></p><p class="wname">${esc(w.name)}</p></div></div>` : ""}
        ${l.summary ? `<p class="d-summary">${esc(l.summary)}</p>` : ""}
        <div style="height:16px"></div>
        ${m ? sec("Your requirements", checklistHtml(m, l)) : ""}
        ${w && w.fit ? sec("Space", fitDrawing(l.space, w.fit)) : l.space && l.space.m2 ? sec("Space", `<p class="sentence"><strong>${esc(cap(l.space.label || "Largest space"))} ${fr(l.space.m2)} m²</strong>${l.space.ceiling ? `, ceiling ${fr(l.space.ceiling, 2)} m` : ""}.</p>`) : ""}
        ${l.market ? sec(rent ? "Rent" : "Price", priceHtml(l.market)) : ""}
        ${sec("Travel", tripsHtml(l.commute))}
        ${(l.flags || []).length || (l.cons || []).length ? sec("Watch out for", points("flags", l.flags) + points("cons", l.cons)) : ""}
        ${rent && l.message ? sec("Application message", `<p class="message" lang="fr">${esc(l.message)}</p><button class="btn" data-act="copy-msg" data-id="${esc(l.id)}">Copy message</button>`) : ""}
        ${(l.questions || []).length ? sec("To ask the agent", `${points("qs", l.questions)}<div style="height:12px"></div><button class="btn" data-act="copy-qs" data-id="${esc(l.id)}">Copy questions</button>`) : ""}
        ${l.text_source === "alert" ? sec("Missing details", `<p class="sentence">The portal page couldn't be read. Paste its description and Claude checks everything again.</p><button class="btn amber" data-act="paste" data-id="${esc(l.id)}">Paste the description</button>`) : ""}
        ${l.description && l.text_source !== "alert" ? sec("The listing", `<p class="desc" lang="fr">${esc(l.description)}</p>`) : ""}
      </div>`;
    },
    overlay() {
      const l = listingById(id);
      if (!l) return "";
      const rent = l.transaction === "rent" && l.message, saved = l.status === "interesting";
      return `<div class="actionbar"><button class="circle reject" data-act="reject" data-id="${esc(id)}" aria-label="Reject">${I.x}</button>
        <button class="circle" data-act="shortlist" data-id="${esc(id)}" aria-pressed="${saved}" aria-label="${saved ? "Shortlisted" : "Shortlist"}">${saved ? I.bookmarkFill : I.bookmark}</button>
        ${rent ? `<button class="go amber" data-act="apply" data-id="${esc(id)}">Copy message &amp; open</button>` : `<button class="go" data-act="open-portal" data-id="${esc(id)}">Open on ${esc(PORTALS[l.source] || "the portal")}</button>`}</div>`;
    },
    mounted(el) {
      const strip = $("[data-strip]", el);
      if (strip) strip.addEventListener("scroll", () => {
        const i = Math.round(strip.scrollLeft / strip.clientWidth);
        $$(".dots i", el).forEach((d, k) => d.classList.toggle("on", k === i));
      }, { passive: true });
    },
  };
}
function openListing(id) {
  const l = listingById(id);
  if (!l) return;
  if (!l.seen) { l.seen = true; persist(); }
  push(detailPage(id));
  refresh(stacks[S.tab][0]);
}
function openFromPush(id) {
  closeSheet();
  if (S.tab !== "listings") selectTab("listings");
  popToRoot("listings");
  S.filter.status = "new";
  refresh(stacks.listings[0]);
  openListing(id);
}

/* ---------- triage ---------- */
const DONE = { interesting: "Shortlisted", visited: "Marked as visited", rejected: "Rejected", new: "Back in To review" };
function setStatus(id, status, note, { undo = true } = {}) {
  const l = listingById(id);
  if (!l) return;
  const before = { status: l.status, note: l.note };
  l.status = status;
  if (note) l.note = note;
  persist();
  refreshAll();
  if (undo) toast(`${DONE[status]}.`, () => { l.status = before.status; l.note = before.note; persist(); refreshAll(); });
}
const REASONS = ["Too far", "Too noisy", "Too much work", "Too expensive", "Too small", "Too dark"];
function askReject(id, after) {
  const l = listingById(id);
  openSheet({
    title: "Reject listing", left: `<button class="pill" data-act="sheet-close">Cancel</button>`,
    body: `<p class="lead">Why reject ${esc(whatLine(l))} in ${esc(l.town)}? Your note is kept in mind for the next listings.</p>
      <div class="chips" style="margin:0 0 14px">${REASONS.map((r) => `<button class="chip" data-reason="${esc(r)}">${esc(r)}</button>`).join("")}</div>
      <div class="group" style="margin:0 0 16px"><div class="cell"><input class="field-input" id="reject-note" maxlength="200" placeholder="Or write your own reason"></div></div>
      <button class="btn primary wide" data-act="reject-confirm">Reject listing</button>`,
    mounted(sh) {
      sh.addEventListener("click", (e) => {
        const r = e.target.closest("[data-reason]");
        if (r) { $("#reject-note", sh).value = r.dataset.reason; $$("[data-reason]", sh).forEach((c) => c.setAttribute("aria-pressed", String(c === r))); }
        if (e.target.closest("[data-act=reject-confirm]")) { const note = $("#reject-note", sh).value.trim(); closeSheet(); setStatus(id, "rejected", note); after && after(); }
      });
    },
  });
}

/* ---------- swipe a row ---------- */
let swipe = null, suppressClick = false;
APP.addEventListener("pointerdown", (e) => {
  const row = e.target.closest(".swipe");
  if (!row || e.button > 0) return;
  swipe = { row, x0: e.clientX, y0: e.clientY, dx: 0, on: false, id: e.pointerId };
});
APP.addEventListener("pointermove", (e) => {
  if (!swipe || e.pointerId !== swipe.id) return;
  const dx = (e.clientX - swipe.x0) / S.scale, dy = (e.clientY - swipe.y0) / S.scale;
  if (!swipe.on) {
    if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { swipe = null; return; }
    if (Math.abs(dx) < 10) return;
    swipe.on = true;
    swipe.row.setPointerCapture(e.pointerId);
  }
  swipe.dx = dx;
  const btn = $(".row", swipe.row), lim = 150, d = Math.abs(dx) > lim ? Math.sign(dx) * (lim + (Math.abs(dx) - lim) * 0.25) : dx;
  btn.style.transform = `translateX(${d}px)`;
  $(".act.left", swipe.row).style.visibility = dx > 0 ? "visible" : "hidden";
  $(".act.right", swipe.row).style.visibility = dx < 0 ? "visible" : "hidden";
  swipe.row.classList.toggle("armed", Math.abs(dx) > 100);
});
function endSwipe() {
  if (!swipe) return;
  const { row, dx, on } = swipe;
  swipe = null;
  if (!on) return;
  suppressClick = true;
  setTimeout(() => { suppressClick = false; }, 60);
  const btn = $(".row", row), id = row.dataset.id, l = listingById(id);
  row.classList.remove("armed");
  if (Math.abs(dx) > 100 && l) {
    btn.style.transition = "transform .22s ease-in";
    btn.style.transform = `translateX(${Math.sign(dx) * 460}px)`;
    setTimeout(() => {
      if (dx > 0) setStatus(id, l.status === "interesting" ? "new" : "interesting");
      else if (l.status === "rejected") setStatus(id, "new");
      else { btn.style.transform = ""; btn.style.transition = ""; askReject(id); }
    }, 200);
  } else { btn.style.transition = "transform .25s"; btn.style.transform = ""; setTimeout(() => { btn.style.transition = ""; }, 260); }
}
APP.addEventListener("pointerup", endSwipe);
APP.addEventListener("pointercancel", endSwipe);

/* ======================================================================================
   Sheets, menus, toasts, the push banner
   ====================================================================================== */
let sheetState = null;
function openSheet({ title, left = "", right = "", body, mounted, onClose }) {
  const layer = $(".sheet-layer", APP);
  layer.innerHTML = `<div class="backdrop" data-act="sheet-close"></div><div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="grab"><i></i></div><div class="sheet-head"><div class="l">${left}</div><h2>${esc(title)}</h2><div class="r">${right}</div></div><div class="sheet-body">${body}</div></div>`;
  const sh = $(".sheet", layer);
  sheetState = { onClose, sh };
  $(".toast", APP).classList.remove("on");
  layer.getBoundingClientRect();
  layer.classList.add("open");
  sh.classList.add("open");
  mounted && mounted(sh);
  let y0 = 0, dy = 0, drag = false;
  const start = (e) => { if (e.target.closest("button")) return; drag = true; y0 = e.clientY; dy = 0; e.currentTarget.setPointerCapture(e.pointerId); sh.style.transition = "none"; };
  const move = (e) => { if (!drag) return; dy = Math.max(0, (e.clientY - y0) / S.scale); sh.style.transform = `translateY(${dy}px)`; };
  const end = () => { if (!drag) return; drag = false; sh.style.transition = ""; if (dy > 110) closeSheet(); else sh.style.transform = ""; };
  for (const h of [$(".grab", sh), $(".sheet-head", sh)]) { h.addEventListener("pointerdown", start); h.addEventListener("pointermove", move); h.addEventListener("pointerup", end); h.addEventListener("pointercancel", end); }
  setTimeout(() => { const f = $("input, textarea", sh); if (f && !matchMedia("(pointer: coarse)").matches) f.focus(); }, 380);
}
function closeSheet() {
  const layer = $(".sheet-layer", APP), sh = $(".sheet", layer);
  if (!sh) return;
  layer.classList.remove("open");
  sh.classList.remove("open");
  sh.style.transform = "";
  const cb = sheetState && sheetState.onClose;
  sheetState = null;
  setTimeout(() => { if (!layer.classList.contains("open")) layer.innerHTML = ""; }, REDUCED ? 0 : 380);
  cb && cb();
}
function openMenu(anchor, items) {
  closeMenu();
  const r = anchor.getBoundingClientRect(), a = APP.getBoundingClientRect(), s = S.scale;
  const menu = document.createElement("div");
  menu.className = "menu glass";
  menu.setAttribute("role", "menu");
  menu.innerHTML = items.map((it) => (it === "-" ? "<hr>" : `<button role="menuitem" class="${it.danger ? "danger" : ""}" data-menu="${esc(it.id)}"><span>${esc(it.label)}</span>${it.check ? "✓" : ""}</button>`)).join("");
  menu.style.top = `${(r.bottom - a.top) / s + 8}px`;
  menu.style.right = `${(a.right - r.right) / s}px`;
  APP.append(menu);
  const onPick = (e) => {
    const b = e.target.closest("[data-menu]");
    if (b) { const it = items.find((x) => x.id === b.dataset.menu); closeMenu(); it && it.run(); }
  };
  menu.addEventListener("click", onPick);
  setTimeout(() => document.addEventListener("pointerdown", outside, true), 0);
  function outside(e) { if (!menu.contains(e.target)) { closeMenu(); } }
  menu._outside = outside;
  $("button", menu).focus({ preventScroll: true });
}
function closeMenu() {
  const m = $(".menu", APP);
  if (m) { document.removeEventListener("pointerdown", m._outside, true); m.remove(); }
}
let toastTimer = 0;
function toast(text, undo) {
  const t = $(".toast", APP);
  t.innerHTML = `<span>${esc(text)}</span>${undo ? `<button>Undo</button>` : ""}`;
  t.classList.add("on");
  if (undo) $("button", t).onclick = () => { t.classList.remove("on"); undo(); };
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("on"), undo ? 5000 : 3200);
}
let bannerTimer = 0;
function showBanner(l) {
  const m = matchFor(l), b = $(".banner", APP);
  const ticks = `Meets ${m.met} of ${m.total} requirements`;
  b.innerHTML = `<span class="appicon">${appIcon(38)}</span><span><span class="h"><b>Cassiopeia</b><span>now</span></span>
    <span class="tt">${esc(m.watch.name)}: ${m.score}/100</span>
    <span class="bd">${esc(`${whatLine(l)} in ${l.town}, ${euro(monthly(l))}${l.transaction === "rent" ? " a month" : ""}.\n${ticks}${l.message ? ", application message ready." : "."}`)}</span></span>`;
  b.dataset.id = l.id;
  b.setAttribute("aria-label", `Notification from Cassiopeia: ${m.watch.name}, ${m.score} out of 100. Open the listing.`);
  b.classList.add("on");
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => b.classList.remove("on"), 7000);
}
(() => {
  const b = $(".banner", APP);
  let y0 = 0, dy = 0, down = false;
  b.addEventListener("pointerdown", (e) => { down = true; y0 = e.clientY; dy = 0; b.setPointerCapture(e.pointerId); });
  b.addEventListener("pointermove", (e) => { if (down) { dy = Math.min(0, (e.clientY - y0) / S.scale); b.style.transform = dy ? `translateY(${dy}px)` : ""; } });
  b.addEventListener("pointerup", () => {
    down = false;
    b.style.transform = "";
    if (dy < -30) { b.classList.remove("on"); return; }
    b.classList.remove("on");
    if (b.dataset.id) openFromPush(b.dataset.id);
  });
})();
function sendPush() {
  let l = listingById(PUSH_LISTING.id);
  if (!l) { l = { ...clone(PUSH_LISTING), firstSeen: Date.now() }; S.listings.unshift(l); }
  else { l.firstSeen = Date.now(); l.status = "new"; l.seen = false; }
  S.pushed = true;
  persist();
  refreshAll();
  setTimeout(() => showBanner(l), 700);
}

/* ======================================================================================
   Copying and the simulated portal page
   ====================================================================================== */
function copy(text) {
  const fallback = () => {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.cssText = "position:fixed;top:-1000px;opacity:0;font-size:16px";
    document.body.append(ta); ta.select(); ta.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  };
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text).then(() => true, fallback);
  } catch (e) { /* fall back */ }
  return Promise.resolve(fallback());
}
function openPortal(l, pasted) {
  openSheet({
    title: "Listing page", left: `<button class="pill" data-act="sheet-close">Done</button>`,
    body: `<div class="browser-bar">${I.lock}<span>${esc((PORTALS[l.source] || "portal").toLowerCase().replace(/[^a-z]/g, ""))}.fr, simulated</span></div>
      <div class="webpage"><h4>${esc(whatLine(l))} in ${esc(l.town)}</h4><div style="color:var(--ink2);font-size:15px">${esc(euro(monthly(l)))}${l.transaction === "rent" ? " a month" : ""}</div>
        <label style="font-size:15px;font-weight:600">Contact the agency<textarea id="portal-msg" placeholder="Your message">${pasted ? esc(l.message || "") : ""}</textarea></label>
        <button class="btn primary" data-act="portal-send">Send message</button></div>
      <p class="foot" style="margin:12px 4px 0">In the app this opens the listing on ${esc(PORTALS[l.source] || "the portal")} in Safari${pasted ? ", and you paste the message Cassiopeia copied" : ""}. Nothing is sent from this prototype.</p>`,
    mounted(sh) { sh.addEventListener("click", (e) => { if (e.target.closest("[data-act=portal-send]")) { closeSheet(); toast("Simulated: nothing was sent."); } }); },
  });
}

/* ======================================================================================
   Claude
   ====================================================================================== */
function waitForClaude(ms) {
  return new Promise((res) => {
    const t0 = Date.now();
    (function tick() {
      if (window.claude && typeof window.claude.use === "function") return res(window.claude);
      if (Date.now() - t0 > ms) return res(null);
      setTimeout(tick, 120);
    })();
  });
}
async function initClaude() {
  const c = await waitForClaude(4000);
  try { S.sample = c ? await c.use("sample") : null; } catch (e) { S.sample = null; }
  S.claude = S.sample ? "on" : "off";
  refreshAll();
}
function claudeError(e) {
  if (e && e.code === "not_granted") { S.sample = null; S.claude = "off"; refreshAll(); return "Claude wasn't allowed in this view."; }
  if (e && e.code === "rate_limited") return "Claude is busy. Try again in a minute.";
  return "Claude couldn't answer this time.";
}
async function claudeJSON(prompt) {
  if (typeof S.sample.json === "function") return await S.sample.json(prompt, { modelTier: "default" });
  const res = await S.sample(prompt + "\n\nReturn JSON only, no other text.", { modelTier: "default" });
  const m = String(res.text || "").match(/[[{][\s\S]*[\]}]/);
  return JSON.parse(m ? m[0] : res.text);
}
function listingsContext() {
  return S.listings.map((l) => {
    const m = matchFor(l);
    if (!m) return "";
    const checks = m.items.map((i) => `${STATUS_WORD[i.s]}: ${i.text}${i.q ? ` (« ${i.q} »)` : ""}`).join("; ");
    return [`[${l.id}] watch "${m.watch.name}", status ${l.status === "interesting" ? "shortlisted" : l.status}, seen ${ago(l.firstSeen).text}`,
      `${whatLine(l, true)} in ${l.town}; ${euro(monthly(l))}${l.transaction === "rent" ? " a month" : ""}${l.was ? ` (was ${euro(l.was)})` : ""}; score ${m.score}/100 (${VERDICT[m.verdict]})`,
      `Requirements: ${checks}`, l.market ? `Price: ${marketShort(l.market)}` : "", shownTrips(l.commute).length ? `Travel: ${shownTrips(l.commute).map((t) => `${t.place} ${t.minutes} min ${MODE[t.mode]}`).join(", ")}` : "",
      l.summary ? `Summary: ${l.summary}` : "", (l.cons || []).length ? `Cons: ${l.cons.join("; ")}` : "", (l.flags || []).length ? `Red flags: ${l.flags.join("; ")}` : "", l.note ? `Their note: ${l.note}` : ""].filter(Boolean).join("\n");
  }).filter(Boolean).join("\n\n");
}
function watchesContext() { return S.watches.map((w) => `- ${w.name} (${w.transaction}): ${w.requirements.map((r) => r.text + (r.nice ? " (nice to have)" : "")).join("; ")}`).join("\n"); }

/* ======================================================================================
   Ask
   ====================================================================================== */
const SUGGESTIONS = Object.keys(CANNED);
function answerHtml(text) {
  let html = esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\[([\w.-]+)\]/g, (all, id) => { const l = listingById(id); return l ? `<button class="cite" data-act="open" data-id="${esc(id)}" aria-label="${esc(`${whatLine(l)} in ${l.town}`)}">${esc(whatLine(l).split(",")[0])}</button>` : all; });
  const out = [];
  let list = [];
  const flush = () => { if (list.length) { out.push(`<ul>${list.map((x) => `<li>${x}</li>`).join("")}</ul>`); list = []; } };
  for (const line of html.split("\n")) {
    const b = line.match(/^\s*(?:[-•*]|\d+\.)\s+(.*)/);
    if (b) { list.push(b[1]); continue; }
    flush();
    if (line.trim()) out.push(`<p>${line}</p>`);
  }
  flush();
  return out.join("");
}
function bubbleHtml(msg, i) {
  if (msg.role === "me") return `<div class="bubble me">${esc(msg.text)}</div>`;
  return `<div class="bubble reply" data-i="${i}">${msg.pending && !msg.text ? `<span class="typing">Reading your listings…</span>` : answerHtml(msg.text)}</div>`;
}
function fallbackAnswer(q) {
  if (CANNED[q]) return CANNED[q];
  const words = (fold(q).match(/[a-z]{4,}/g) || []).filter((w) => !["which", "what", "with", "have", "should", "there", "flat", "house", "listing", "listings"].includes(w));
  const hits = S.listings.filter((l) => words.some((w) => fold(l.description + " " + l.summary).includes(w))).slice(0, 3);
  return hits.length ? `Claude isn't available in this view, so here are listings that mention your words: ${hits.map((l) => `[${l.id}]`).join(", ")}.`
    : "Claude isn't available in this view. Try one of the suggested questions.";
}
async function ask(q) {
  const page = stacks.ask[0];
  S.ask.push({ role: "me", text: q });
  const msg = { role: "app", text: "", pending: true };
  S.ask.push(msg);
  refresh(page);
  scrollAskToEnd();
  if (S.sample) {
    const history = S.ask.slice(-8, -2).map((m) => `${m.role === "me" ? "Person" : "Cassiopeia"}: ${m.text}`).join("\n");
    const prompt = `You are Cassiopeia, an assistant that helps one person find a home in France. Answer from the listings below only.
Rules: answer in the language of the question; at most 5 short sentences or a short list; cite every listing you mention by its id in square brackets, like [zola-t3]; prices in euros; if nothing fits, say so; don't invent facts.

About the person: ${S.profile}

Their watches:
${watchesContext()}

Listings Cassiopeia has seen:
${listingsContext()}
${history ? `\nConversation so far:\n${history}\n` : ""}
Question: ${q}`;
    try {
      const res = await S.sample(prompt, { cache: false, onText: ({ text }) => { msg.text = text; msg.pending = false; updateLastBubble(); } });
      msg.text = res.text || msg.text;
    } catch (e) {
      msg.text = `${claudeError(e)} ${fallbackAnswer(q)}`;
    }
  } else {
    await delay(650);
    msg.text = fallbackAnswer(q);
  }
  msg.pending = false;
  refresh(page);
  scrollAskToEnd();
}
function updateLastBubble() {
  const page = stacks.ask[0], i = S.ask.length - 1, el = page.el && $(`.bubble[data-i="${i}"]`, page.el);
  if (el) { el.innerHTML = answerHtml(S.ask[i].text); scrollAskToEnd(); }
}
function scrollAskToEnd() { const sc = $(".scroller", stacks.ask[0].el); sc.scrollTop = sc.scrollHeight; }
const askRoot = {
  key: "ask", title: "Ask",
  render() {
    const note = S.claude === "on" ? "Claude answers from the listings Cassiopeia has seen." : S.claude === "checking" ? "Connecting to Claude…" : "Claude isn't available in this view, so answers are samples.";
    return `<h1 class="large-title">Ask</h1><p class="claude-note">${esc(note)}</p>
      ${S.ask.length ? `<div class="thread">${S.ask.map(bubbleHtml).join("")}</div>`
        : `<div class="ask-intro">${SUGGESTIONS.map((s) => `<button class="suggest" data-act="suggest" data-q="${esc(s)}">${I.sparkle}<span>${esc(s)}</span></button>`).join("")}</div>`}
      <div style="height:90px"></div>`;
  },
  overlay: () => `<form class="composer glass" data-form="ask"><label class="sr" for="ask-input">Ask about your listings</label>
    <textarea id="ask-input" rows="1" placeholder="Ask about your listings" enterkeyhint="send"></textarea>
    <button type="submit" aria-label="Send" disabled>${I.up}</button></form>`,
  mounted(el) {
    const f = $("[data-form=ask]", el), ta = $("textarea", f), btn = $("button", f);
    ta.addEventListener("input", () => { btn.disabled = !ta.value.trim(); ta.style.height = "auto"; ta.style.height = Math.min(120, ta.scrollHeight) + "px"; });
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } });
    f.addEventListener("submit", (e) => { e.preventDefault(); const q = ta.value.trim(); if (!q) return; ta.value = ""; btn.disabled = true; ask(q); });
  },
};

/* ======================================================================================
   Watches
   ====================================================================================== */
const watchesRoot = {
  key: "watches", title: "Watches",
  trail: () => `<button class="circle" data-act="new-watch" aria-label="New watch">${I.plus}</button>`,
  render() {
    return `<h1 class="large-title">Watches</h1><p class="subtitle">Each watch is a search with your own requirements. Every listing is checked against them.</p>
      ${S.watches.map((w) => {
        const n = toReview(w.id), sl = S.listings.filter((l) => l.watch === w.id && l.status === "interesting").length;
        return `<button class="wcard" data-act="edit-watch" data-id="${esc(w.id)}"><div class="wsky">${field(w.id, 40, 380, 112)}${constellation((bestFor(w) || { items: w.requirements.map(() => ({ s: "unknown" })) }).items.map((i) => i.s), w.id, { step: 34, height: 70, night: true })}<span class="wname">${esc(w.name)}</span></div>
          <span class="winfo"><span class="s">${esc(watchSentence(w))}</span><span class="c">${n ? `${n} to review` : "Nothing to review"}${sl ? `, ${sl} shortlisted` : ""}, ${w.requirements.length} requirements</span></span></button>`;
      }).join("") || `<div class="empty"><strong>No watches.</strong>Tap + to describe what you're looking for.</div>`}`;
  },
};
function editorPage(id) {
  return {
    key: "watch:" + id, title: "Watch", noTabbar: false,
    render() {
      const w = watchById(id);
      if (!w) return `<p class="empty">This watch is gone.</p>`;
      const missing = S.listings.some((l) => l.watch === w.id && l.text_source !== "alert" && w.requirements.some((r) => !(l.checks || {})[r.id]));
      const rent = w.transaction === "rent";
      const maxB = rent ? 3000 : 1000000, minB = rent ? 300 : 80000, stepB = rent ? 10 : 5000;
      return `<h1 class="large-title" style="padding-bottom:14px">Edit watch</h1>
        <div class="group"><div class="cell"><input class="field-input" data-bind="name" value="${esc(w.name)}" aria-label="Name" maxlength="60"></div></div>
        <h2 class="group-title">Looking for</h2>
        <div class="group"><div class="cell" style="display:block"><div class="seg" style="margin:0"><button data-act="w-trans" data-v="buy" aria-pressed="${!rent}">Buy</button><button data-act="w-trans" data-v="rent" aria-pressed="${rent}">Rent</button></div></div>
          <div class="cell" style="display:block"><div class="chips">${[["maison", "House"], ["appartement", "Flat"], ["loft", "Loft"]].map(([v, t]) => `<button class="chip" data-act="w-type" data-v="${v}" aria-pressed="${w.types.includes(v)}">${t}</button>`).join("")}</div></div>
          <div class="range-row"><div class="top"><span>${rent ? "Rent up to" : "Budget up to"}</span><b>${esc(euro(w.max_price))}${rent ? " a month" : ""}</b></div><input type="range" data-bind="max_price" min="${minB}" max="${maxB}" step="${stepB}" value="${w.max_price}" aria-label="Maximum price"></div>
          <div class="cell"><span class="grow"><span class="t">Around</span></span><input class="field-input" style="text-align:right;max-width:160px" data-bind="center" value="${esc(w.center || "")}" aria-label="Town"></div>
          <div class="range-row"><div class="top"><span>Within</span><b>${fr(w.radius_km)} km</b></div><input type="range" data-bind="radius_km" min="1" max="80" step="1" value="${w.radius_km}" aria-label="Distance"></div></div>
        <h2 class="group-title">Requirements</h2>
        <div class="group">${w.requirements.map((r, i) => `<div class="req-row"><span class="bullet${r.nice ? "" : " must"}" aria-hidden="true"></span><span class="txt">${esc(r.text)}</span>
            <span style="display:flex;gap:6px"><button class="kind${r.nice ? "" : " must"}" data-act="w-nice" data-i="${i}" aria-label="${r.nice ? "Nice to have, make it a must-have" : "Must-have, make it nice to have"}">${r.nice ? "Nice" : "Must"}</button>
            <button class="kind" data-act="w-del" data-i="${i}" aria-label="Delete requirement">${I.x.replace('width="22" height="22"', 'width="14" height="14"')}</button></span></div>`).join("")}
          <form class="add-req" data-form="add-req"><input id="new-req" placeholder="Add a requirement, in your words" maxlength="160" aria-label="New requirement"><button class="pill primary" type="submit">Add</button></form></div>
        <p class="group-foot">Must-haves count fully and a missed one caps the score at 40. Nice-to-haves count half.</p>
        ${missing ? `<div class="group"><button class="cell" data-act="w-check" ${S.sample ? "" : "disabled"}><span class="grow"><span class="t" style="font-weight:600${S.sample ? "" : ";color:var(--ink2)"}">${S.busy ? "Claude is reading your listings…" : "Check my listings with Claude"}</span>
            <span class="s">${S.sample ? "New requirements show as not said until the listings are read again." : "Needs Claude, which isn't available in this view."}</span></span></button></div>` : ""}
        <h2 class="group-title">Alerts</h2>
        <div class="group"><div class="range-row"><div class="top"><span>Push from</span><b>${w.min_score}/100</b></div><input type="range" data-bind="min_score" min="30" max="95" step="5" value="${w.min_score}" aria-label="Push threshold"></div>
          <div class="cell"><span class="grow"><span class="t">Price drops</span><span class="s">When a listing that matches gets cheaper</span></span><button class="toggle" role="switch" data-act="w-drops" aria-checked="${w.drops !== false}" aria-label="Price drops"></button></div></div>
        <div class="group"><button class="cell danger" data-act="w-delete"><span class="grow"><span class="t">Delete watch</span></span></button></div>`;
    },
    mounted(el) {
      const w = watchById(id);
      if (!w) return;
      const pct = (inp) => inp.style.setProperty("--pct", `${((inp.value - inp.min) / (inp.max - inp.min)) * 100}%`);
      $$("input[type=range]", el).forEach(pct);
      $$("[data-bind]", el).forEach((inp) => {
        inp.addEventListener("input", () => {
          if (inp.type === "range") pct(inp);
          const k = inp.dataset.bind;
          w[k] = inp.type === "range" ? Number(inp.value) : inp.value;
          const b = inp.closest(".range-row") && $(".top b", inp.closest(".range-row"));
          if (b) b.textContent = k === "max_price" ? euro(w[k]) + (w.transaction === "rent" ? " a month" : "") : k === "radius_km" ? `${fr(w[k])} km` : `${w[k]}/100`;
          persist();
          refresh(stacks.listings[0]);
          refresh(stacks.watches[0]);
        });
      });
      $("[data-form=add-req]", el).addEventListener("submit", (e) => {
        e.preventDefault();
        const inp = $("#new-req", el), t = inp.value.trim();
        if (!t) return;
        w.requirements.push({ id: "c" + Date.now().toString(36), text: cap(t) });
        persist();
        refreshAll();
        toast("Requirement added.");
      });
    },
  };
}
function normWatch(v, text) {
  const types = (Array.isArray(v.types) ? v.types : []).filter((t) => ["maison", "appartement", "loft"].includes(t));
  const reqs = (Array.isArray(v.requirements) ? v.requirements : []).map((r) => (typeof r === "string" ? { text: r } : r)).filter((r) => r && r.text).slice(0, 8)
    .map((r, i) => ({ id: "c" + Date.now().toString(36) + i, text: cap(String(r.text).slice(0, 160)), nice: !!r.nice }));
  const transaction = v.transaction === "rent" ? "rent" : "buy";
  return { id: "w" + Date.now().toString(36), name: String(v.name || text.slice(0, 40)).slice(0, 60), transaction, types: types.length ? types : [transaction === "rent" ? "appartement" : "maison"],
    max_price: Number(v.max_price) > 0 ? Number(v.max_price) : transaction === "rent" ? 1200 : 400000, center: v.center ? String(v.center).slice(0, 40) : "", radius_km: Number(v.radius_km) > 0 ? Math.min(80, Number(v.radius_km)) : 10,
    min_score: 60, drops: true, requirements: reqs };
}
function parseLocally(text) {
  const t = fold(text);
  const rent = /\b(rent|renting|louer|location|loyer)\b/.test(t);
  const types = [/(house|maison)/.test(t) && "maison", /(flat|apartment|appartement)/.test(t) && "appartement", /loft/.test(t) && "loft"].filter(Boolean);
  const num = t.match(/(\d[\d\s.]*)\s*(k|000|€|euros?)/);
  let max = num ? Number(num[1].replace(/[\s.]/g, "")) * (num[2] === "k" ? 1000 : 1) : 0;
  const town = (text.match(/\b(?:in|à|near|around)\s+([A-ZÉ][\wéèêàç-]+)/) || [])[1] || "";
  const parts = text.split(/,|;|\bwith\b|\bavec\b|\band\b|\bet\b/i).map((s) => s.trim()).filter((s) => s.length > 4 && !/\d/.test(s) && !/(rent|buy|louer|acheter|flat|house|maison|appartement)/i.test(s));
  return { name: text.split(/[,.]/)[0].slice(0, 40), transaction: rent ? "rent" : "buy", types, max_price: max, center: town, radius_km: 10, requirements: parts.slice(0, 5).map((p) => ({ text: p })) };
}
function newWatchSheet() {
  openSheet({
    title: "New watch", left: `<button class="pill" data-act="sheet-close">Cancel</button>`,
    body: `<p class="lead">Describe what you're looking for in your own words, including what no portal can filter on.</p>
      <div class="group" style="margin:0 0 14px"><div class="cell"><textarea class="field-input" id="nw-text" maxlength="600" placeholder="A flat to rent in Lyon under 1 200 €, with a bathtub, a room for a piano and a park nearby"></textarea></div></div>
      <button class="btn primary wide" data-act="nw-go">${S.sample ? "Create with Claude" : "Create watch"}</button>
      <p class="foot" style="margin:10px 4px 0">${S.sample ? "Claude turns your words into filters and requirements you can edit." : "Claude isn't available in this view, so the watch is made from your words as written."}</p>
      <div id="nw-out"></div>`,
    mounted(sh) {
      let made = null;
      sh.addEventListener("click", async (e) => {
        if (e.target.closest("[data-act=nw-go]")) {
          const text = $("#nw-text", sh).value.trim(), btn = e.target.closest("button");
          if (!text) { $("#nw-text", sh).focus(); return; }
          btn.disabled = true;
          btn.textContent = S.sample ? "Claude is reading…" : "Creating…";
          try {
            const raw = S.sample ? await claudeJSON(`Turn this home-search description (France) into a Cassiopeia watch. Return JSON only, shaped like:
{"name": "short name in English, under 40 characters", "transaction": "buy" or "rent", "types": ["maison" and/or "appartement" and/or "loft"], "max_price": number in euros (a month for rentals) or null, "center": "town" or null, "radius_km": number or null, "requirements": [{"text": "one thing a listing's text or photos can confirm, in plain English", "nice": false}]}
Requirements: 3 to 6, leave out price, place and type (those are filters), "nice": true only for nice-to-haves.
Description: """${text}"""`) : parseLocally(text);
            made = normWatch(raw || {}, text);
          } catch (err) { made = normWatch(parseLocally(text), text); toast(claudeError(err)); }
          btn.disabled = false;
          btn.textContent = "Try again";
          $("#nw-out", sh).innerHTML = `<div class="preview"><div class="wn">${esc(made.name)}</div><div style="font-size:15px;color:var(--ink2)">${esc(watchSentence(made))}</div>
            <ul>${made.requirements.map((r) => `<li><span class="bullet${r.nice ? "" : " must"}" aria-hidden="true"></span><span>${esc(r.text)}${r.nice ? " (nice to have)" : ""}</span></li>`).join("") || "<li>No requirements yet: add some after.</li>"}</ul>
            <button class="btn amber wide" data-act="nw-add">Add this watch</button></div>`;
        }
        if (e.target.closest("[data-act=nw-add]") && made) {
          S.watches.push(made);
          persist();
          closeSheet();
          refreshAll();
          if (S.tab !== "watches") selectTab("watches");
          popToRoot("watches");
          push(editorPage(made.id));
          toast("Watch added.");
        }
      });
    },
  });
}
async function checkListings(w, ls, reqIds) {
  /* Claude reads each listing for the given requirements; quotes are verified here. */
  const reqs = w.requirements.filter((r) => reqIds.includes(r.id));
  const raw = await claudeJSON(`Check each French property listing below against these requirements. Return JSON only, shaped like:
{"results": [{"id": "listing id", "checks": {"requirement id": {"status": "met" | "likely" | "unknown" | "not_met", "quote": "words copied exactly from the listing, or empty"}}}]}
met: the text clearly says so. likely: strongly suggested. not_met: the text says otherwise. unknown: not said.
Quotes: 3 to 12 words copied exactly from the listing, in French.
Requirements:
${reqs.map((r) => `${r.id}: ${r.text}${r.nice ? " (nice to have)" : ""}`).join("\n")}
Listings:
${ls.map((l) => `[${l.id}] ${l.description}`).join("\n\n")}`);
  let n = 0;
  for (const res of (raw && raw.results) || []) {
    const l = ls.find((x) => x.id === res.id);
    if (!l || !res.checks) continue;
    l.checks = l.checks || {};
    for (const r of reqs) {
      const c = res.checks[r.id];
      if (c && WEIGHT[c.status] !== undefined) { l.checks[r.id] = verified(c.status, c.quote, l.description); n++; }
    }
  }
  return n;
}
async function recheckWatch(w) {
  if (!S.sample || S.busy) return;
  const ls = S.listings.filter((l) => l.watch === w.id && l.text_source !== "alert");
  const ids = w.requirements.filter((r) => ls.some((l) => !(l.checks || {})[r.id])).map((r) => r.id);
  if (!ids.length) return;
  S.busy = true;
  refreshAll();
  try { await checkListings(w, ls, ids); toast(`Claude checked ${ls.length} listings.`); } catch (e) { toast(claudeError(e)); }
  S.busy = false;
  persist();
  refreshAll();
}

/* ---------- add a listing by pasting it ---------- */
function addSheet(prefill) {
  const l0 = prefill && listingById(prefill);
  openSheet({
    title: l0 ? "Paste the description" : "Add a listing", left: `<button class="pill" data-act="sheet-close">Cancel</button>`,
    body: `<p class="lead">${l0 ? "Paste the full description from the portal page." : "Found a listing elsewhere? Paste its description and Claude checks it against your watches, with quotes."}</p>
      <div class="group" style="margin:0 0 14px">${l0 ? "" : `<div class="cell"><input class="field-input" id="add-url" type="url" placeholder="Link (optional)"></div>`}
        <div class="cell"><textarea class="field-input" id="add-text" placeholder="Paste the listing text here" style="min-height:160px"></textarea></div></div>
      <button class="btn primary wide" data-act="add-go" ${S.sample ? "" : "disabled"}>${S.sample ? "Check it with Claude" : "Needs Claude"}</button>
      <p class="foot" style="margin:10px 4px 0">${S.sample ? "Try it with a real listing you're considering." : "Claude isn't available in this view. On your server, Cassiopeia reads pasted listings itself."}</p>`,
    mounted(sh) {
      sh.addEventListener("click", async (e) => {
        if (!e.target.closest("[data-act=add-go]")) return;
        const text = $("#add-text", sh).value.trim(), btn = e.target.closest("button");
        if (text.length < 40) { toast("Paste the listing's full text first."); return; }
        btn.disabled = true;
        btn.textContent = "Claude is reading the listing…";
        try {
          const l = await analyzePaste(text, l0);
          closeSheet();
          if (l0) { refreshAll(); toast("Listing checked again."); }
          else openFromPush(l.id);
        } catch (err) { toast(claudeError(err)); btn.disabled = false; btn.textContent = "Check it with Claude"; }
      });
    },
  });
}
async function analyzePaste(text, existing) {
  const ws = existing ? [watchById(existing.watch)] : S.watches;
  const raw = await claudeJSON(`Read this French property listing and check it against the person's watches. Return JSON only, shaped like:
{"watch": "id of the watch it fits best", "transaction": "buy" | "rent", "type": "maison" | "appartement" | "loft" | "autre", "price": number or null (monthly rent for rentals), "charges_included": true | false | null, "surface_m2": number or null, "rooms": number or null, "land_m2": number or null, "floor": number or null, "town": string or null, "postcode": string or null, "energy": "A".."G" or null,
 "summary": "one sentence in English", "largest_space": {"label": "room name in French", "m2": number or null, "length_m": number or null, "width_m": number or null, "ceiling_m": number or null},
 "checks": {"requirement id": {"status": "met" | "likely" | "unknown" | "not_met", "quote": "3 to 12 words copied exactly from the listing, or empty"}},
 "cons": ["up to 3, English"], "red_flags": ["up to 3, English"], "questions": ["2 or 3 precise questions for the agent, in French"], "application_message": "for rentals only, in French, written from the person's profile and this listing; null for a sale"}
Never invent a figure the text doesn't give.
Watches:
${ws.map((w) => `${w.id}: ${w.name} (${w.transaction}, ${w.types.join("/")}, up to ${w.max_price} €${w.center ? `, around ${w.center}` : ""})\n${w.requirements.map((r) => `  ${r.id}: ${r.text}${r.nice ? " (nice to have)" : ""}`).join("\n")}`).join("\n")}
The person: ${S.profile}
Listing:
"""${text}"""`);
  const w = watchById(raw.watch) || ws[0];
  const checks = {};
  for (const r of w.requirements) { const c = (raw.checks || {})[r.id]; if (c && WEIGHT[c.status] !== undefined) checks[r.id] = verified(c.status, c.quote, text); }
  const num = (v) => (typeof v === "number" && isFinite(v) && v > 0 ? v : null);
  const sp = raw.largest_space || {};
  const fields = {
    watch: w.id, transaction: raw.transaction === "rent" ? "rent" : "buy", type: TYPES[raw.type] ? raw.type : "autre", price: num(raw.price), charges_included: raw.charges_included === true,
    surface: num(raw.surface_m2), rooms: num(raw.rooms), land: num(raw.land_m2), floor: typeof raw.floor === "number" ? raw.floor : null, town: raw.town || "Unknown town", postcode: raw.postcode || "",
    energy: /^[A-G]$/.test(raw.energy || "") ? raw.energy : null, summary: String(raw.summary || ""), checks,
    space: { label: sp.label || "", m2: num(sp.m2), length: num(sp.length_m), width: num(sp.width_m), ceiling: num(sp.ceiling_m) },
    cons: (raw.cons || []).slice(0, 3).map(String), flags: (raw.red_flags || []).slice(0, 3).map(String), questions: (raw.questions || []).slice(0, 3).map(String),
    message: raw.transaction === "rent" && raw.application_message ? String(raw.application_message) : null, description: text, text_source: "manual",
  };
  if (existing) { Object.assign(existing, fields, { photos: existing.photos }); persist(); return existing; }
  const l = { id: "paste-" + Date.now().toString(36), source: "pasted", status: "new", firstSeen: Date.now(), photos: [], market: null, commute: null, ...fields };
  S.listings.unshift(l);
  persist();
  return l;
}

/* ======================================================================================
   You
   ====================================================================================== */
const youRoot = {
  key: "you", title: "You",
  render() {
    const st = S.settings, p = S.places[0] || { name: "Work", address: "", modes: [] };
    const tog = (k, t, s) => `<div class="cell"><span class="grow"><span class="t">${t}</span>${s ? `<span class="s">${s}</span>` : ""}</span><button class="toggle" role="switch" data-act="set" data-k="${k}" aria-checked="${!!st[k]}" aria-label="${t}"></button></div>`;
    return `<h1 class="large-title">You</h1><p class="subtitle">What Cassiopeia knows about you, and how it reaches you.</p>
      <h2 class="group-title">For landlords</h2>
      <div class="group"><div class="cell"><textarea class="field-input" data-bind-me="profile" aria-label="Your introduction" maxlength="600">${esc(S.profile)}</textarea></div></div>
      <p class="group-foot">Claude writes your rental applications from this, in French. Leave out anything you wouldn't put in an application.</p>
      <h2 class="group-title">Places</h2>
      <div class="group"><div class="cell"><span class="grow"><span class="t">${esc(p.name)}</span><input class="field-input" style="font-size:15px;color:var(--ink2)" data-bind-place="address" value="${esc(p.address)}" aria-label="Work address"></span></div>
        <div class="cell" style="display:block"><div class="chips">${[["car", "By car"], ["walk", "On foot"]].map(([m, t]) => `<button class="chip" data-act="place-mode" data-v="${m}" aria-pressed="${p.modes.includes(m)}">${t}</button>`).join("")}</div></div></div>
      <p class="group-foot">Travel times on each listing come from the IGN route planner.</p>
      <h2 class="group-title">Alerts</h2>
      <div class="group">${tog("strong", "Matches above your thresholds", "Each watch sets its own score")}${tog("rentFirst", "Rentals first", "Top priority, with the application message ready")}${tog("drops", "Price drops")}${tog("quiet", "Quiet hours", "No pushes from 22:00 to 7:00")}</div>
      <h2 class="group-title">Sources</h2>
      <div class="group"><div class="cell"><span class="grow"><span class="t">Portal alert emails</span><span class="s">Your alerts mailbox, checked every 2 minutes</span></span></div>
        <div class="cell"><span class="grow"><span class="t">Past sales</span><span class="s">Loire-Atlantique, 2023 to 2025 (DVF)</span></span></div>
        <div class="cell"><span class="grow"><span class="t">Rent map</span><span class="s">Government rent indicators, 2025</span></span></div></div>
      <h2 class="group-title">Appearance</h2>
      <div class="group"><div class="cell" style="display:block"><div class="seg" style="margin:0">${[["system", "Automatic"], ["light", "Light"], ["dark", "Dark"]].map(([v, t]) => `<button data-act="appearance" data-v="${v}" aria-pressed="${st.appearance === v}">${t}</button>`).join("")}</div></div>
        <div class="palettes" role="group" aria-label="Colours">${PALETTES.map((pl) => `<button class="pal" data-act="palette" data-v="${pl.id}" aria-pressed="${palette() === pl.id}">${swatch(pl)}<span class="pn">${pl.name}</span></button>`).join("")}</div></div>
      <p class="group-foot">${esc(PALETTES.find((pl) => pl.id === palette()).note)}</p>
      <h2 class="group-title">Prototype</h2>
      <div class="group"><button class="cell" data-act="push"><span class="grow"><span class="t">Send a new listing</span><span class="s">A rental arrives as a push, as it would from your alerts</span></span>${I.chev}</button>
        <button class="cell" data-act="reset"><span class="grow"><span class="t" style="color:var(--red)">Reset the demo</span><span class="s">Listings, watches and your edits go back to the samples</span></span></button></div>
      <p class="group-foot">Not part of the app. Sample listings and photo placeholders. Claude: ${S.claude === "on" ? "connected" : S.claude === "checking" ? "connecting" : "not available in this view"}.</p>`;
  },
  mounted(el) {
    const ta = $("[data-bind-me=profile]", el);
    if (ta) ta.addEventListener("input", () => { S.profile = ta.value; persist(); });
    const ad = $("[data-bind-place=address]", el);
    if (ad) ad.addEventListener("input", () => { S.places[0].address = ad.value; persist(); });
  },
};

/* ======================================================================================
   Taps
   ====================================================================================== */
APP.addEventListener("click", (e) => {
  if (suppressClick) { e.preventDefault(); e.stopPropagation(); return; }
  const starEl = e.target.closest("[data-req]");
  if (starEl) {
    const li = $(`#req-${starEl.dataset.req}`, top().el);
    if (li) { li.scrollIntoView({ block: "center", behavior: REDUCED ? "auto" : "smooth" }); li.classList.add("flash"); setTimeout(() => li.classList.remove("flash"), 1400); }
    return;
  }
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const act = b.dataset.act, id = b.dataset.id, l = id && listingById(id);
  switch (act) {
    case "back": pop(); break;
    case "tab": selectTab(b.dataset.tab); break;
    case "watch": S.filter.watch = id; S.filter.weak = false; refresh(stacks.listings[0]); break;
    case "status": S.filter.status = b.dataset.v; refresh(stacks.listings[0]); break;
    case "weak": S.filter.weak = !S.filter.weak; refresh(stacks.listings[0]); break;
    case "sort": openMenu(b, Object.entries(SORT_LABEL).map(([k, t]) => ({ id: k, label: t === "Best match" ? "Best match first" : t === "Newest" ? "Newest first" : "Cheapest first", check: S.filter.sort === k, run: () => { S.filter.sort = k; refresh(stacks.listings[0]); } }))); break;
    case "open": openListing(id); break;
    case "add": addSheet(); break;
    case "paste": addSheet(id); break;
    case "reject": askReject(id, () => { if (top().key === "listing:" + id) pop(); }); break;
    case "shortlist": if (l) setStatus(id, l.status === "interesting" ? "new" : "interesting"); break;
    case "apply": if (l) { const p = copy(l.message || ""); p.then((ok) => toast(ok ? "Message copied. Paste it in the contact form." : "Copy the message from the Application message section.")); openPortal(l, true); } break;
    case "open-portal": if (l) openPortal(l, false); break;
    case "copy-msg": if (l) copy(l.message || "").then((ok) => { b.textContent = ok ? "Copied" : "Select the text to copy it"; }); break;
    case "copy-qs": if (l) copy(l.questions.map((q) => "- " + q).join("\n")).then((ok) => { b.textContent = ok ? "Copied" : "Select the text to copy it"; }); break;
    case "more": if (l) openMenu(b, [
      ...(l.status !== "visited" ? [{ id: "v", label: "Mark as visited", run: () => setStatus(id, "visited") }] : []),
      ...(l.status !== "new" ? [{ id: "n", label: "Back to To review", run: () => setStatus(id, "new") }] : []),
      ...(S.sample && l.description && l.text_source !== "alert" ? [{ id: "r", label: "Check again with Claude", run: () => recheckOne(l) }] : []),
      "-", { id: "o", label: `Open on ${PORTALS[l.source] || "the portal"}`, run: () => openPortal(l, false) },
    ]); break;
    case "sheet-close": closeSheet(); break;
    case "suggest": ask(b.dataset.q); break;
    case "new-watch": newWatchSheet(); break;
    case "edit-watch": push(editorPage(id)); break;
    case "w-trans": { const w = watchById(top().key.slice(6)); w.transaction = b.dataset.v; w.max_price = w.transaction === "rent" ? 1100 : 400000; persist(); refreshAll(); break; }
    case "w-type": { const w = watchById(top().key.slice(6)), v = b.dataset.v; w.types = w.types.includes(v) ? w.types.filter((x) => x !== v) : [...w.types, v]; persist(); refreshAll(); break; }
    case "w-nice": { const w = watchById(top().key.slice(6)), r = w.requirements[+b.dataset.i]; r.nice = !r.nice; persist(); refreshAll(); toast(r.nice ? "Now a nice-to-have. Scores updated." : "Now a must-have. Scores updated."); break; }
    case "w-del": { const w = watchById(top().key.slice(6)), i = +b.dataset.i, r = w.requirements.splice(i, 1)[0]; persist(); refreshAll(); toast("Requirement deleted.", () => { w.requirements.splice(i, 0, r); persist(); refreshAll(); }); break; }
    case "w-drops": { const w = watchById(top().key.slice(6)); w.drops = w.drops === false; persist(); refresh(top()); break; }
    case "w-check": recheckWatch(watchById(top().key.slice(6))); break;
    case "w-delete": { const w = watchById(top().key.slice(6)); const i = S.watches.indexOf(w); S.watches.splice(i, 1); if (S.filter.watch === w.id) S.filter.watch = ""; persist(); pop(); refreshAll(); toast("Watch deleted.", () => { S.watches.splice(i, 0, w); persist(); refreshAll(); }); break; }
    case "set": S.settings[b.dataset.k] = !S.settings[b.dataset.k]; persist(); refresh(top()); break;
    case "place-mode": { const p = S.places[0], v = b.dataset.v; p.modes = p.modes.includes(v) ? p.modes.filter((x) => x !== v) : [...p.modes, v]; persist(); refresh(top()); break; }
    case "appearance": S.settings.appearance = b.dataset.v; persist(); applyTheme(); refresh(top()); syncSide(); break;
    case "palette": S.settings.palette = b.dataset.v; persist(); applyPalette(); refresh(top()); syncSide(); break;
    case "push": sendPush(); break;
    case "reset": resetDemo(); break;
  }
});
async function recheckOne(l) {
  const w = watchById(l.watch);
  toast("Claude is reading the listing…");
  try { await checkListings(w, [l], w.requirements.map((r) => r.id)); persist(); refreshAll(); toast("Checked again with Claude."); } catch (e) { toast(claudeError(e)); }
}
function resetDemo() {
  try { localStorage.removeItem(KEY); } catch (e) { /* nothing saved */ }
  S.watches = clone(SEED_WATCHES); S.listings = seedListings(); S.profile = SEED_PROFILE; S.places = clone(SEED_PLACES);
  S.settings = { appearance: "system", palette: S.settings.palette || "verdigris", strong: true, rentFirst: true, drops: true, quiet: false };
  S.filter = { watch: "", status: "new", sort: "score", weak: false }; S.ask = []; S.pushed = false;
  closeSheet();
  TABS.forEach((t) => popToRoot(t));
  selectTab("listings");
  applyTheme();
  refreshAll();
  syncSide();
  toast("The demo is back to the samples.");
}

/* ======================================================================================
   Theme, device frame, keyboard, start
   ====================================================================================== */
const darkMq = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  const a = S.settings.appearance;
  APP.dataset.mode = a !== "system" ? a : ROOT.dataset.theme === "dark" || ROOT.dataset.theme === "light" ? ROOT.dataset.theme : darkMq.matches ? "dark" : "light";
}
darkMq.addEventListener("change", applyTheme);
const palette = () => (PALETTES.some((p) => p.id === S.settings.palette) ? S.settings.palette : "verdigris");
function applyPalette() {
  const p = PALETTES.find((x) => x.id === palette());
  ROOT.dataset.palette = p.id;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", p.night);
}
new MutationObserver(applyTheme).observe(ROOT, { attributes: true, attributeFilter: ["data-theme"] });
const fullMq = matchMedia("(max-width: 700px), (max-height: 620px)");
function layout() {
  ROOT.classList.toggle("full", fullMq.matches);
  if (fullMq.matches) { S.scale = 1; return; }
  const sideBelow = innerWidth < 900;
  const s = Math.min(1, (innerHeight - (sideBelow ? 24 : 48)) / 898, (innerWidth - 32) / 426);
  S.scale = Math.max(0.5, s);
  ROOT.style.setProperty("--s", S.scale.toFixed(3));
}
addEventListener("resize", layout);
if (window.visualViewport) {
  visualViewport.addEventListener("resize", () => {
    if (!ROOT.classList.contains("full")) return;
    const kb = Math.max(0, innerHeight - visualViewport.height);
    APP.style.setProperty("--kb", kb + "px");
    APP.classList.toggle("kb-open", kb > 80);
  });
}
function syncSide() {
  $$("[data-side-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sideMode === (S.settings.appearance === "system" ? APP.dataset.mode : S.settings.appearance))));
  $$("[data-side-palette]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sidePalette === palette())));
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-side]");
  if (!b) return;
  const a = b.dataset.side;
  if (a === "push") { if (S.tab !== "listings") selectTab("listings"); popToRoot("listings"); sendPush(); }
  if (a === "reset") resetDemo();
  if (a === "mode") { S.settings.appearance = b.dataset.sideMode; persist(); applyTheme(); refreshAll(); syncSide(); }
  if (a === "palette") { S.settings.palette = b.dataset.sidePalette; persist(); applyPalette(); refreshAll(); syncSide(); }
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if ($(".menu", APP)) closeMenu(); else if (sheetState) closeSheet(); else if (stacks[S.tab].length > 1) pop();
});

function launch() {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const el = document.createElement("div");
  el.className = "launch" + (still ? " still" : "");
  el.setAttribute("role", "img");
  el.setAttribute("aria-label", "Cassiopeia");
  el.innerHTML = launchHtml();
  APP.appendChild(el);
  const go = () => { if (el.classList.contains("out")) return; el.classList.add("out"); setTimeout(() => el.remove(), 520); };
  el.addEventListener("click", go);
  setTimeout(go, still ? 700 : 2400);
}
function start() {
  APP.dataset.tab = S.tab;
  applyPalette();
  layout();
  applyTheme();
  const roots = { listings: listingsRoot, ask: askRoot, watches: watchesRoot, you: youRoot };
  for (const t of TABS) {
    const p = roots[t];
    p.depth = 0;
    view(t).append(makePage(p));
    stacks[t].push(p);
    view(t).hidden = t !== S.tab;
  }
  $(".statusbar .icons", APP).innerHTML = I.signal + I.wifi + I.battery;
  chrome();
  syncSide();
  launch();
  initClaude();
  if (!S.pushed) setTimeout(() => { if (!S.pushed && !sheetState) { if (S.tab === "listings" && stacks.listings.length === 1) sendPush(); } }, 9000);
}
start();
