/* Hey Fabs HQ — static front end. No framework, no build step. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const main = $("#main");
  const state = { drops: null, roadmap: null, repos: null, videos: null, config: {}, filters: { q: "", workload: "", status: "all" }, rm: { q: "", product: "", status: "upcoming", type: "all", view: "list" }, shown: 60 };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safeUrl = (u) => (/^https?:\/\//i.test(u) ? esc(u) : "#");
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const fmtMonth = (iso) => `${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
  const fmtDay = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const compact = (n) => (n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + "k" : String(n));

  async function load(name) {
    try {
      const r = await fetch(`data/${name}.json`, { cache: "no-cache" });
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    } catch (e) { return null; }
  }

  /* ---------- views ---------- */
  function dropCard(d) {
    const badge = d.went_ga ? `<span class="badge went">Now GA</span>` : `<span class="badge ${d.status}">${d.status === "ga" ? "GA" : "Preview"}</span>`;
    const when = d.date ? (d.date_precision === "month" ? fmtMonth(d.date) : fmtDay(d.date)) : "";
    const whyDate = { "ga-month": "Microsoft only publishes the month for this one", "added-to-docs": "Day this was added to Microsoft's What's new page", "git-history": "Day this was first listed on Microsoft's What's new page", "first-seen": "Day Hey Fabs HQ first spotted it", "linked-post": d.date_precision === "day" ? "Day the linked announcement post was published" : "Month of the linked announcement post" }[d.date_basis] || "";
    const links = (d.links || []).slice(0, 2).map((l, i) => `<a href="${safeUrl(l.url)}" rel="noopener" target="_blank">${i ? esc(l.label || "More") : "Read more"} ↗</a>`).join("");
    return `<article class="card">
      <div class="meta">${badge}<span class="tag">${esc(d.workload)}</span>${when ? `<span title="${esc(whyDate)}">${esc(when)}</span>` : ""}</div>
      <h3>${esc(d.title)}</h3>
      <p class="clamp">${esc(d.summary)}</p>
      ${links ? `<div class="links">${links}</div>` : ""}
    </article>`;
  }

  function videoCard(v) {
    return `<a class="card video" href="${safeUrl(v.url)}" target="_blank" rel="noopener">
      <img src="${safeUrl(v.thumbnail)}" alt="" loading="lazy" width="480" height="270">
      <div class="pad"><h3>${esc(v.title)}</h3>
      <div class="meta">${v.is_short ? '<span class="badge preview">Short</span>' : ""}<span>${v.published ? esc(fmtDay(v.published)) : ""}</span>${v.views != null ? `<span>${esc(compact(v.views))} views</span>` : ""}</div></div></a>`;
  }

  function repoCard(r) {
    return `<article class="card">
      <div class="meta">${r.featured ? '<span class="badge went">Featured</span>' : ""}${r.language ? `<span class="tag">${esc(r.language)}</span>` : ""}</div>
      <h3><a class="title" href="${safeUrl(r.url)}" target="_blank" rel="noopener">${esc(r.title || r.name)}</a></h3>
      <p>${esc(r.description || "No description yet.")}</p>
      <div class="repo-stats"><span>★ ${esc(r.stars)}</span><span>⑂ ${esc(r.forks)}</span><span>Updated ${esc(fmtDay(r.pushed_at))}</span></div>
    </article>`;
  }

  const emptyVideos = () => `<div class="empty">No videos loaded yet. Watch on <a href="${safeUrl(state.videos?.channel_url || "https://www.youtube.com/@Hey-Fabricators")}" target="_blank" rel="noopener">YouTube</a>.</div>`;
  const emptyRepos = () => `<div class="empty">Repos are on their way. Follow <a href="${safeUrl(state.repos?.org_url || "https://github.com/hey-fabricators")}" target="_blank" rel="noopener">hey-fabricators on GitHub</a>.</div>`;

  function home() {
    const d = state.drops, items = d?.items || [];
    const latest = items.filter((i) => i.date).slice(0, 6);
    const c = d?.counts || {};
    const videos = (state.videos?.videos || []).slice(0, 3);
    const repos = (state.repos?.repos || []).slice(0, 3);
    return `
    <section class="hero">
      <h1>Hey <span aria-label="Fabricators!">Fabr<i class="l-i" aria-hidden="true">!</i>cat<i class="l-o">o</i>rs<i class="l-x">!</i></span><br>What's <em>new</em> in Fabric?</h1>
      <p class="lead">Every Fabric feature drop, the Hey Fabs repos and the latest videos, kept up to date automatically.</p>
      ${d ? `<div class="stats">
        <div class="stat"><b>${esc(c.preview)}</b><span>features in preview</span></div>
        <div class="stat"><b>${esc(c.ga)}</b><span>recently GA</span></div>
        <div class="stat"><b>${esc(c.went_ga)}</b><span>went GA since we started watching</span></div></div>` : ""}
    </section>
    <div class="section-head"><h2>Latest <em>drops</em></h2><a href="#drops">All drops →</a></div>
    ${latest.length ? `<div class="grid">${latest.map(dropCard).join("")}</div>` : `<div class="empty">Drops couldn't be loaded. Try again shortly.</div>`}
    <div class="section-head"><h2>New on <em>YouTube</em></h2><a href="#videos">All videos →</a></div>
    ${videos.length ? `<div class="grid">${videos.map(videoCard).join("")}</div>` : emptyVideos()}
    <div class="section-head"><h2>From the <em>repos</em></h2><a href="#repos">All repos →</a></div>
    ${repos.length ? `<div class="grid">${repos.map(repoCard).join("")}</div>` : emptyRepos()}`;
  }

  function filterDrops() {
    const { q, workload, status } = state.filters;
    const needle = q.trim().toLowerCase();
    return (state.drops?.items || []).filter((i) => {
      if (workload && i.workload !== workload) return false;
      if (status === "preview" && i.status !== "preview") return false;
      if (status === "ga" && i.status !== "ga") return false;
      if (status === "went" && !i.went_ga) return false;
      if (needle && !(`${i.title} ${i.summary} ${i.workload}`.toLowerCase().includes(needle))) return false;
      return true;
    });
  }

  function dropsView() {
    if (!state.drops) return `<h1>Fabric <em>drops</em></h1><div class="empty">Drops couldn't be loaded. Try again shortly.</div>`;
    const { workloads } = state.drops, f = state.filters;
    const pill = (id, label) => `<button class="pill" data-status="${id}" aria-pressed="${f.status === id}">${label}</button>`;
    return `
    <h1>Fabric <em>drops</em></h1>
    <p class="lead">Compiled from Microsoft's What's new page. Items marked <em>Now GA</em> were previews when we first saw them.</p>
    <div class="toolbar">
      <input type="search" id="q" placeholder="Search drops…" aria-label="Search drops" value="${esc(f.q)}">
      <select id="workload" aria-label="Filter by workload"><option value="">All workloads</option>${workloads.map((w) => `<option${w === f.workload ? " selected" : ""}>${esc(w)}</option>`).join("")}</select>
      <div class="pills" role="group" aria-label="Filter by status">${pill("all", "All")}${pill("preview", "Preview")}${pill("ga", "GA")}${pill("went", "Went GA")}</div>
    </div>
    <div id="results"></div>`;
  }

  function renderResults() {
    const box = $("#results");
    if (!box) return;
    const list = filterDrops();
    const slice = list.slice(0, state.shown);
    let html = `<div class="count">${list.length} drop${list.length === 1 ? "" : "s"}</div>`;
    if (!list.length) html += `<div class="empty">Nothing matches those filters.</div>`;
    let current = null;
    for (const d of slice) {
      const label = d.date ? fmtMonth(d.date) : "Undated";
      if (label !== current) {
        if (current !== null) html += `</div>`;
        current = label;
        const note = d.date ? "" : `<small>Microsoft doesn't publish a date for these preview features</small>`;
        html += `<h2 class="month">${esc(label)}${note}</h2><div class="tl grid">`;
      }
      html += dropCard(d);
    }
    if (current !== null) html += `</div>`;
    if (list.length > slice.length) html += `<button class="btn ghost more" id="more">Show ${Math.min(60, list.length - slice.length)} more</button>`;
    box.innerHTML = html;
    $("#more")?.addEventListener("click", () => { state.shown += 60; renderResults(); });
  }


  /* ---------- weekly email signup (Buttondown). Stays hidden until config.json has "buttondownUsername" ---------- */
  function setupSubscribe() {
    const user = String(state.config?.buttondownUsername || "").trim();
    const box = $("#subscribe");
    if (!box || !/^[A-Za-z0-9_-]+$/.test(user)) return;
    box.innerHTML = `<h2 id="sub-title">Get the weekly Fabric roundup</h2>
      <p>One email a week with what's new and what moved on the roadmap. Nothing changed? Nothing sent.</p>
      <form action="https://buttondown.com/api/emails/embed-subscribe/${user}" method="post" target="popupwindow" class="subform">
        <label class="sr" for="sub-email">Email address</label>
        <input type="email" name="email" id="sub-email" placeholder="you@example.com" required autocomplete="email">
        <button class="btn" type="submit">Subscribe</button>
      </form>
      <small>Powered by <a href="https://buttondown.com" rel="noopener">Buttondown</a>. Unsubscribe any time.</small>`;
    box.querySelector("form").addEventListener("submit", () => window.open(`https://buttondown.com/${user}`, "popupwindow"));
    box.hidden = false;
    const jump = $("#btn-subscribe");
    if (jump) {
      jump.hidden = false;
      jump.addEventListener("click", () => {
        box.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
        setTimeout(() => $("#sub-email")?.focus({ preventScroll: true }), 350);
      });
    }
  }

  /* ---------- roadmap ---------- */
  const nowYM = () => new Date().getFullYear() * 100 + new Date().getMonth() + 1;
  // A planned item is "overdue" once the period it was targeted for has ended and Microsoft still lists it as planned.
  const phase = (r) => (r.status === "shipped" ? "shipped" : r.status === "planned" ? (r.sort < nowYM() ? "overdue" : "upcoming") : "other");

  function roadmapCard(r) {
    const ph = phase(r), planned = r.status === "planned";
    const type = r.type === "ga" ? `<span class="badge ga">${planned ? "Going GA" : "GA"}</span>` : r.type === "preview" ? `<span class="badge preview">${planned ? "Going to preview" : "Preview"}</span>` : "";
    const stat = ph === "shipped" ? `<span class="badge shipped">Shipped</span>` : ph === "overdue" ? `<span class="badge planned">Overdue</span>` : ph === "upcoming" ? `<span class="badge planned">Planned</span>` : `<span class="badge">${esc(r.status)}</span>`;
    const moved = r.moved_from && planned ? `<span class="moved" title="The target changed since we started watching">moved from ${esc(r.moved_from)}</span>` : "";
    const late = ph === "overdue" ? `<span class="moved" title="Planned for a period that has ended, and Microsoft still lists it as planned">target passed</span>` : "";
    return `<article class="card ${esc(ph)}">
      <div class="meta">${stat}${type}<span class="tag">${esc(r.product)}</span><span>${esc(r.when)}</span>${moved}${late}</div>
      <h3>${esc(r.title)}</h3>
      ${r.description ? `<p class="clamp">${esc(r.description)}</p>` : ""}
      <div class="links"><a href="${safeUrl(r.url)}" rel="noopener" target="_blank">On the Fabric roadmap ↗</a></div>
    </article>`;
  }

  function filterRoadmap() {
    const { q, product, status, type } = state.rm, needle = q.trim().toLowerCase();
    return (state.roadmap?.items || []).filter((i) => {
      const ph = phase(i);
      if (product && i.product !== product) return false;
      if (status !== "all" && ph !== status) return false;
      if (type !== "all" && i.type !== type) return false;
      if (needle && !(`${i.title} ${i.description} ${i.product}`.toLowerCase().includes(needle))) return false;
      return true;
    });
  }

  /* delivery record: how much of what was promised has shipped? */
  const qLabel = (sort) => `Q${(sort % 100) / 3} ${String(Math.floor(sort / 100)).slice(2)}`;
  function deliveryStats() {
    const items = state.roadmap.items, now = nowYM(), byQ = new Map(), byP = new Map();
    for (const r of items) {
      const ph = phase(r);
      if (ph === "other" || r.sort === 999999 || (r.sort % 100) % 3 !== 0) continue;
      const q = byQ.get(r.sort) || { sort: r.sort, shipped: 0, overdue: 0, upcoming: 0 };
      q[ph]++; byQ.set(r.sort, q);
      if (ph !== "upcoming") { const p = byP.get(r.product) || { product: r.product, shipped: 0, overdue: 0 }; p[ph]++; byP.set(r.product, p); }
    }
    const quarters = [...byQ.values()].filter((q) => q.sort >= 202403).sort((a, b) => a.sort - b.sort);
    const due = items.filter((r) => r.sort < now && (r.status === "shipped" || r.status === "planned"));
    const shipped = due.filter((r) => r.status === "shipped").length;
    const products = [...byP.values()].map((p) => ({ ...p, n: p.shipped + p.overdue, rate: p.shipped / (p.shipped + p.overdue) })).filter((p) => p.n >= 8).sort((a, b) => b.rate - a.rate);
    return { quarters, products, due: due.length, shipped, overdue: due.length - shipped, moved: items.filter((r) => r.moved_from && r.status === "planned").length };
  }

  function quarterChart(quarters) {
    const W = 720, H = 270, L = 38, B = 28, T = 14, R = 8, bw = Math.min(34, (W - L - R) / quarters.length - 8);
    const max = Math.max(...quarters.map((q) => q.shipped + q.overdue + q.upcoming)), nice = Math.ceil(max / 50) * 50;
    const y = (v) => T + (H - T - B) * (1 - v / nice), step = (W - L - R) / quarters.length;
    const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => { const v = Math.round(nice * f); return `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" class="axis">${v}</text>`; }).join("");
    const bars = quarters.map((q, i) => {
      const x = L + i * step + (step - bw) / 2; let top = H - B;
      const seg = ["shipped", "overdue", "upcoming"].map((k) => {
        if (!q[k]) return "";
        const h = (H - T - B) * (q[k] / nice), yy = top - h; top = yy - 2; // 2px gap between segments
        return `<rect x="${x}" y="${yy}" width="${bw}" height="${Math.max(h, 1)}" rx="3" class="seg ${k}"/>`;
      }).join("");
      const tip = `${qLabel(q.sort)} target: ${q.shipped} shipped, ${q.overdue} still planned (overdue), ${q.upcoming} upcoming`;
      return `<g data-tip="${esc(tip)}" tabindex="0" aria-label="${esc(tip)}">${seg}<rect x="${L + i * step}" y="${T}" width="${step}" height="${H - T - B}" fill="transparent"/><text x="${x + bw / 2}" y="${H - 8}" text-anchor="middle" class="axis">${qLabel(q.sort)}</text></g>`;
    }).join("");
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Roadmap items by target quarter: shipped, overdue and upcoming" class="chart">${grid}${bars}</svg>`;
  }

  function productBars(products) {
    return `<div class="hbars">${products.map((p) => {
      const pct = Math.round(p.rate * 100), tip = `${p.product}: ${p.shipped} of ${p.n} due items shipped (${pct}%)`;
      return `<div class="hrow" data-tip="${esc(tip)}" tabindex="0" aria-label="${esc(tip)}"><span class="hname">${esc(p.product)}</span>
        <span class="htrack"><span class="hfill" style="width:${Math.max(pct, 1)}%"></span></span><span class="hval">${pct}% <small>${p.shipped}/${p.n}</small></span></div>`;
    }).join("")}</div>`;
  }

  function deliveryView() {
    const d = deliveryStats(), pct = d.due ? Math.round((d.shipped / d.due) * 100) : 0;
    const legend = `<div class="legend"><span><i class="sw shipped"></i>Shipped</span><span><i class="sw overdue"></i>Target passed, still planned</span><span><i class="sw upcoming"></i>Upcoming</span></div>`;
    const table = `<details class="tableview"><summary>Show as a table</summary><table><thead><tr><th>Target</th><th>Shipped</th><th>Overdue</th><th>Upcoming</th></tr></thead><tbody>${d.quarters.map((q) => `<tr><td>${qLabel(q.sort)}</td><td>${q.shipped}</td><td>${q.overdue}</td><td>${q.upcoming}</td></tr>`).join("")}</tbody></table></details>`;
    return `
    <div class="stats">
      <div class="stat"><b>${pct}%</b><span>of items whose target date has passed are shipped (${d.shipped} of ${d.due})</span></div>
      <div class="stat"><b>${d.overdue}</b><span>items past their target and still listed as planned</span></div>
      ${d.moved ? `<div class="stat"><b>${d.moved}</b><span>planned items whose target has moved since we started watching</span></div>` : ""}
    </div>
    <h2 class="month">Items by target quarter</h2>
    ${legend}<div class="chartbox">${quarterChart(d.quarters)}</div>${table}
    <h2 class="month">Delivery by product area<small>Share of due items that have shipped. Areas with fewer than 8 due items are left out.</small></h2>
    ${productBars(d.products)}
    <p class="note">How to read this: Microsoft's roadmap lists a target quarter for each item. "Shipped" and "planned" are Microsoft's own status labels. Items Microsoft quietly removes or re-dates disappear from the feed, so these numbers are probably kinder than the full story. From now on Hey Fabs HQ records when a planned item's target moves, and those moves appear here. The roadmap doesn't say <em>when</em> something shipped, only whether it did.</p>`;
  }

  function roadmapView() {
    if (!state.roadmap) return `<h1>Fabric <em>roadmap</em></h1><div class="empty">The roadmap isn't loaded yet. It appears after the next scheduled update. Meanwhile it's on <a href="https://roadmap.fabric.microsoft.com" target="_blank" rel="noopener">Microsoft's roadmap site</a>.</div>`;
    const f = state.rm, products = [...new Set(state.roadmap.items.map((i) => i.product))].sort();
    const pill = (group, id, label) => `<button class="pill" data-rm="${group}" data-val="${id}" aria-pressed="${f[group] === id}">${label}</button>`;
    const tabs = `<div class="pills" role="group" aria-label="Roadmap view">${pill("view", "list", "What's coming")}${pill("view", "delivery", "Delivery record")}</div>`;
    const head = `<h1>Fabric <em>roadmap</em></h1>
    <p class="lead">${f.view === "delivery" ? "How well Microsoft is hitting the dates on its own roadmap." : "What Microsoft says is coming next, from the official Fabric roadmap. Dates are targets, not promises, and they do move."}</p>${tabs}`;
    if (f.view === "delivery") return `${head}<div id="rresults" class="delivery">${deliveryView()}</div>`;
    return `${head}
    <div class="toolbar">
      <input type="search" id="rq" placeholder="Search the roadmap…" aria-label="Search the roadmap" value="${esc(f.q)}">
      <select id="rproduct" aria-label="Filter by product area"><option value="">All product areas</option>${products.map((w) => `<option${w === f.product ? " selected" : ""}>${esc(w)}</option>`).join("")}</select>
      <div class="pills" role="group" aria-label="Filter by status">${pill("status", "upcoming", "Upcoming")}${pill("status", "overdue", "Overdue")}${pill("status", "shipped", "Shipped")}${pill("status", "all", "All")}</div>
      <div class="pills" role="group" aria-label="Filter by release type">${pill("type", "all", "Any")}${pill("type", "preview", "Preview")}${pill("type", "ga", "GA")}</div>
    </div>
    <div id="rresults"></div>`;
  }

  function renderRoadmap() {
    const box = $("#rresults");
    if (!box || state.rm.view === "delivery") return;
    const list = filterRoadmap(), slice = list.slice(0, state.shown);
    let html = `<div class="count">${list.length} item${list.length === 1 ? "" : "s"}</div>`;
    if (!list.length) html += `<div class="empty">Nothing matches those filters.</div>`;
    let current = null;
    for (const r of slice) {
      if (r.when !== current) {
        if (current !== null) html += `</div>`;
        current = r.when;
        html += `<h2 class="month">${esc(r.when)}</h2><div class="tl grid">`;
      }
      html += roadmapCard(r);
    }
    if (current !== null) html += `</div>`;
    if (list.length > slice.length) html += `<button class="btn ghost more" id="rmore">Show ${Math.min(60, list.length - slice.length)} more</button>`;
    box.innerHTML = html;
    $("#rmore")?.addEventListener("click", () => { state.shown += 60; renderRoadmap(); });
  }

  function bindRoadmap() {
    let t;
    $("#rq")?.addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.rm.q = e.target.value; state.shown = 60; renderRoadmap(); }, 120); });
    $("#rproduct")?.addEventListener("change", (e) => { state.rm.product = e.target.value; state.shown = 60; renderRoadmap(); });
    document.querySelectorAll("[data-rm]").forEach((p) => p.addEventListener("click", () => {
      state.rm[p.dataset.rm] = p.dataset.val; state.shown = 60;
      if (p.dataset.rm === "view") { render(); return; }
      document.querySelectorAll(`[data-rm="${p.dataset.rm}"]`).forEach((x) => x.setAttribute("aria-pressed", String(x === p)));
      renderRoadmap();
    }));
    bindTips();
  }

  // hover / focus tooltips for chart marks
  function bindTips() {
    let tip = $("#charttip");
    if (!tip) { tip = document.createElement("div"); tip.id = "charttip"; tip.hidden = true; document.body.append(tip); }
    const show = (el, x, y) => { tip.textContent = el.dataset.tip; tip.hidden = false; tip.style.left = Math.min(x + 12, innerWidth - 280) + "px"; tip.style.top = y + 14 + scrollY + "px"; };
    document.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("mousemove", (e) => show(el, e.clientX, e.clientY));
      el.addEventListener("mouseleave", () => { tip.hidden = true; });
      el.addEventListener("focus", () => { const r = el.getBoundingClientRect(); show(el, r.left, r.bottom); });
      el.addEventListener("blur", () => { tip.hidden = true; });
    });
  }

  const videosView = () => `<h1>Latest <em>videos</em></h1><p class="lead">Straight from the Hey Fabricators! channel.</p>
    ${state.videos?.videos?.length ? `<div class="grid">${state.videos.videos.map(videoCard).join("")}</div>` : emptyVideos()}`;
  const reposView = () => `<h1>Hey Fabs <em>repos</em></h1><p class="lead">Open-source Fabric goodies from the <a href="${safeUrl(state.repos?.org_url || "https://github.com/hey-fabricators")}" target="_blank" rel="noopener">hey-fabricators</a> org.</p>
    ${state.repos?.repos?.length ? `<div class="grid">${state.repos.repos.map(repoCard).join("")}</div>` : emptyRepos()}`;

  /* ---------- router ---------- */
  const routes = { home, drops: dropsView, roadmap: roadmapView, repos: reposView, videos: videosView };
  function render() {
    const route = (location.hash.slice(1) || "home").split("?")[0];
    const name = routes[route] ? route : "home";
    main.innerHTML = routes[name]();
    document.querySelectorAll(".nav a").forEach((a) => (a.dataset.route === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
    if (name === "drops") { bindDrops(); renderResults(); }
    if (name === "roadmap" && state.roadmap) { bindRoadmap(); renderRoadmap(); }
    window.scrollTo({ top: 0 });
  }
  function bindDrops() {
    let t;
    $("#q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.filters.q = e.target.value; state.shown = 60; renderResults(); }, 120); });
    $("#workload").addEventListener("change", (e) => { state.filters.workload = e.target.value; state.shown = 60; renderResults(); });
    document.querySelectorAll(".pill").forEach((p) => p.addEventListener("click", () => {
      state.filters.status = p.dataset.status; state.shown = 60;
      document.querySelectorAll(".pill").forEach((x) => x.setAttribute("aria-pressed", String(x === p)));
      renderResults();
    }));
  }

  /* ---------- dialog ---------- */
  // One row of buttons: an optional primary action (closes the dialog once it finishes) plus Cancel/Close.
  function showDialog(title, html, primary) {
    $("#dlg-title").textContent = title;
    $("#dlg-content").innerHTML = html;
    const row = $("#dlg-actions");
    row.innerHTML = "";
    const dlg = $("#dlg");
    if (primary) {
      const go = document.createElement("button");
      go.type = "button"; go.className = "btn teal"; go.textContent = primary.label;
      go.addEventListener("click", () => {
        // close straight away; the subscribe work carries on in the background
        const job = primary.run();
        dlg.close();
        Promise.resolve(job).catch(() => { /* the browser's own prompt reports denials */ });
      });
      row.append(go);
    }
    const close = document.createElement("button");
    close.type = "button"; close.className = primary ? "btn ghost" : "btn"; close.textContent = primary ? "Cancel" : "Close";
    close.addEventListener("click", () => dlg.close());
    row.append(close);
    dlg.showModal();
  }

  // Temporary: keep OneSignal's own log lines so a failed subscribe can show why.
  const osLog = [];
  ["log", "info", "warn", "error", "debug"].forEach((m) => {
    const orig = console[m].bind(console);
    console[m] = (...a) => { try { const t = a.map((x) => (x && x.message) || (typeof x === "object" ? JSON.stringify(x) : String(x))).join(" "); if (/onesignal|push|service ?worker|subscri/i.test(t)) { osLog.push(`${m}: ${t}`.slice(0, 170)); if (osLog.length > 60) osLog.shift(); } } catch (e) { /* ignore */ } orig(...a); };
  });
  window.addEventListener("unhandledrejection", (e) => osLog.push(`rejection: ${String((e.reason && e.reason.message) || e.reason)}`.slice(0, 170)));

  // Temporary diagnostic: ask the browser's push service directly and report exactly what happens.
  async function pushDiagnosis() {
    const lines = ["Permission granted, but OneSignal got no subscription."];
    try {
      const reg = await navigator.serviceWorker.getRegistration();
      lines.push(`Service worker: ${reg ? (reg.active ? "active" : "not active") + ", scope " + new URL(reg.scope).pathname : "none registered"}`);
      if (reg && reg.pushManager) {
        const b64 = "BM34AVsBCwEy2fugPQbgaiKHg7P_oz5Um4pYiNbGYyPoHjxoxdyxMgp_0ROpLafwSqlhC52nh4hmIQXE_vChxM4";
        const key = Uint8Array.from(atob(b64.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
        try {
          const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
          lines.push(`Browser push subscribe: OK (${new URL(sub.endpoint).host}), so the browser side works.`);
        } catch (e) { lines.push(`Browser push subscribe FAILED: ${e.name}: ${e.message}`); }
      } else lines.push("No pushManager on the registration.");
    } catch (e) { lines.push(`Diagnosis error: ${e.message}`); }
    lines.push("OneSignal log (last lines):", ...osLog.slice(-9));
    lines.push("(Tap to dismiss. Screenshot this for Johnny.)");
    return lines.join("\n");
  }

  let toastTimer;
  function toast(msg, ms = 9000) {
    let t = $("#toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; t.setAttribute("role", "status"); document.body.append(t); }
    t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, ms);
    t.onclick = () => { t.hidden = true; };
  }

  /* ---------- install as app ---------- */
  let deferred = null;
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  function setupInstall() {
    const btn = $("#btn-install");
    if (standalone) return;
    window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; btn.hidden = false; });
    window.addEventListener("appinstalled", () => { btn.hidden = true; deferred = null; });
    if (isIOS) btn.hidden = false;
    btn.addEventListener("click", async () => {
      if (deferred) { deferred.prompt(); await deferred.userChoice; deferred = null; btn.hidden = true; }
      else if (isIOS) showDialog("Install on iPhone or iPad", `<p>Tap the <b>Share</b> button in Safari, then <b>Add to Home Screen</b>.</p><p>Installing is also what lets iOS deliver push alerts, so do this before turning on alerts.</p>`);
    });
  }

  /* ---------- push notifications (OneSignal, optional) ---------- */
  function setupNotify() {
    const appId = state.config.onesignalAppId;
    if (!appId) return;
    // OneSignal wants paths from the site root, e.g. "/hey-fabs-hq/" on a project Pages site
    const base = location.pathname.replace(/[^/]*$/, "");
    const btn = $("#btn-notify");
    btn.hidden = false;
    const topics = [["drops", "New Fabric drops and GA announcements"], ["videos", "New Hey Fabricators! videos"], ["repos", "New Hey Fabs repos"]];
    const s = document.createElement("script");
    s.src = "https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.page.js"; s.defer = true; document.head.append(s);
    window.OneSignalDeferred = window.OneSignalDeferred || [];
    OneSignalDeferred.push(async (OneSignal) => {
      try { OneSignal.Debug.setLogLevel("trace"); } catch (e) { /* ignore */ }
      await OneSignal.init({ appId, serviceWorkerPath: base.slice(1) + "sw.js", serviceWorkerParam: { scope: base }, notifyButton: { enable: false } });
    });
    btn.addEventListener("click", () => {
      if (isIOS && !standalone) return showDialog("Add to Home Screen first", `<p>iPhone and iPad only allow push alerts for installed apps. Tap <b>Share → Add to Home Screen</b>, open Hey Fabs HQ from your home screen, then come back here.</p>`);
      showDialog("Alerts", `<p>Choose what you want to hear about.</p>${topics.map(([k, l]) => `<label class="toggle"><input type="checkbox" data-topic="${k}" checked> ${esc(l)}</label>`).join("")}`, {
        label: "Turn on alerts",
        run: () => {
          // read the ticks now, before the dialog closes
          const tags = {}; document.querySelectorAll("[data-topic]").forEach((c) => (tags[c.dataset.topic] = c.checked ? "1" : "0"));
          return new Promise((resolve) => OneSignalDeferred.push(async (OneSignal) => {
            const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
            let step = "asking permission";
            try {
              await OneSignal.Notifications.requestPermission();
              const perm = Notification.permission;
              if (perm !== "granted") { toast(`Alerts are off: the browser permission is "${perm}". Allow notifications for this site in your browser settings, then try again.`); return resolve(); }
              step = "subscribing";
              await OneSignal.User.PushSubscription.optIn();
              step = "saving topics";
              await OneSignal.User.addTags(tags);
              step = "confirming the subscription";
              for (let i = 0; i < 60 && !OneSignal.User.PushSubscription.id; i++) await sleep(500);
              if (!OneSignal.User.PushSubscription.id) { toast(await pushDiagnosis(), 120000); return resolve(); }
              toast("Alerts are on ✓ You'll hear about the topics you ticked."); resolve();
            } catch (e) {
              toast(`Alerts failed while ${step}: ${e && e.message ? e.message : e}`); resolve();
            }
          }));
        },
      });
    });
  }

  /* ---------- light / dark toggle ---------- */
  function setupTheme() {
    const btn = $("#btn-theme"), root = document.documentElement, meta = $("#meta-theme");
    const apply = (t, save) => {
      root.dataset.theme = t;
      btn.textContent = t === "dark" ? "☀️" : "🌙";
      btn.setAttribute("aria-label", t === "dark" ? "Switch to light mode" : "Switch to dark mode");
      if (meta) meta.content = t === "dark" ? "#060F20" : "#f5f8fc";
      if (save) { try { localStorage.setItem("hq-theme", t); } catch (e) { /* private mode */ } }
    };
    apply(root.dataset.theme === "light" ? "light" : "dark", false);
    btn.addEventListener("click", () => apply(root.dataset.theme === "dark" ? "light" : "dark", true));
    // follow the device setting until the visitor picks one themselves
    matchMedia("(prefers-color-scheme: light)").addEventListener?.("change", (e) => {
      let saved = null; try { saved = localStorage.getItem("hq-theme"); } catch (err) { /* ignore */ }
      if (!saved) apply(e.matches ? "light" : "dark", false);
    });
  }

  /* ---------- boot ---------- */
  function showError(e) { main.innerHTML = `<div class="empty"><b>Something went wrong loading the app.</b><br><code>${esc(e && (e.stack || e.message || e))}</code></div>`; }
  window.addEventListener("error", (ev) => showError(ev.error || ev.message));
  window.addEventListener("unhandledrejection", (ev) => showError(ev.reason));

  async function boot() {
    [state.drops, state.roadmap, state.repos, state.videos, state.config] = await Promise.all([load("drops"), load("roadmap"), load("repos"), load("videos"), fetch("config.json").then((r) => r.json()).catch(() => ({}))]);
    setupSubscribe();
    const stamp = [state.drops, state.roadmap, state.repos, state.videos].map((d) => d?.generated_at).filter(Boolean).sort().pop();
    if (stamp) $("#updated").textContent = `Updated ${new Date(stamp).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}`;
    window.addEventListener("hashchange", render);
    render(); setupTheme(); setupInstall(); setupNotify();
    if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
      navigator.serviceWorker.register("sw.js").catch(() => {});
    }
  }
  boot();
})();
