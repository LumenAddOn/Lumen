/* Tags pane (inside the Browse sidebar). Mouse-first:
     ☆ on hover ............. add to Favorites (decks starred on the home screen show here too)
     click a tag ............ show its cards (stays highlighted)
     click › / double-click .. open the folder        breadcrumb / ‹ .. go back up
     hover + / − ............ narrow the current search / exclude
   Keyboard works too (↑↓, Enter, →/←) but is never required. */
(function () {
function boot() {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const I = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>',
    tag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.4" fill="currentColor"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="currentColor" opacity=".9"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/></svg>',
    chev: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5l7 7-7 7"/></svg>',
    deck: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="4" y="3" width="13" height="17" rx="2"/><path d="M8 3v17"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 3.2l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z"/></svg>',
    starO: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3.2l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>',
  };
  document.body.innerHTML = `
    <div class="find" id="find">${I.search}<input id="q" placeholder="Filter tags" spellcheck="false" autocomplete="off"><span class="x" id="x" title="Clear">×</span></div>
    <div class="crumbs" id="crumbs"></div>
    <div class="list" id="list"><div class="loading">Loading tags…</div></div>`;
  const $ = (id) => document.getElementById(id);
  const q = $("q"), list = $("list"), crumbs = $("crumbs"), find = $("find");

  const clean = (seg) => {
    let s = seg.replace(/^[#^!$*]+/, "");
    const t = s.replace(/^\d+[_.\- ]+/, "");
    if (t) s = t;
    return s.replace(/_/g, " ").trim() || seg;
  };
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = (n) => (n >= 10000 ? Math.round(n / 1000) + "k" : n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(n));

  let nodes = new Map(), roots = [], flat = [], favTags = [], favDecks = [], resRoots = [], active = null;
  let at = null, query = "", items = [], kb = -1;

  function build(tags) {
    nodes = new Map(); roots = [];
    for (const [raw, n] of tags) {
      const parts = raw.split("::");
      nodes.set(raw.toLowerCase(), { raw, parts, n, name: clean(parts[parts.length - 1]), kids: [], depth: parts.length });
    }
    for (const node of nodes.values()) {
      const pk = node.parts.slice(0, -1).join("::").toLowerCase();
      const parent = pk && nodes.get(pk);
      node.parent = parent || null;
      (parent ? parent.kids : roots).push(node);
      node.path = node.parts.slice(0, -1).map(clean).join(" › ");
      node.hay = (node.parts.map(clean).join(" ") + " " + node.raw).toLowerCase();
      node.leaf = node.name.toLowerCase();
    }
    const byRaw = (a, b) => a.raw.localeCompare(b.raw, undefined, { numeric: true, sensitivity: "base" });
    for (const node of nodes.values()) node.kids.sort(byRaw);
    roots.sort((a, b) => b.n - a.n || byRaw(a, b));
    flat = [...nodes.values()];
  }
  function search(text) {
    const toks = text.toLowerCase().split(/\s+/).filter(Boolean), res = [];
    for (const node of flat) {
      let ok = true, score = 0;
      for (const t of toks) {
        if (!node.hay.includes(t)) { ok = false; break; }
        score += node.leaf.startsWith(t) ? 30 : node.leaf.includes(t) ? 20 : node.hay.includes(" " + t) ? 8 : 2;
      }
      if (ok) res.push([score + Math.log10(node.n + 1) * 3 - node.depth * 1.5, node]);
    }
    res.sort((a, b) => b[0] - a[0]);
    return res.slice(0, 150).map((r) => r[1]);
  }
  function hl(text, toks) {
    let out = esc(text);
    for (const t of toks) {
      const i = out.toLowerCase().indexOf(esc(t).toLowerCase());
      if (t && i >= 0 && !/<[^>]*$/.test(out.slice(0, i))) out = out.slice(0, i) + "<mark>" + out.slice(i, i + esc(t).length) + "</mark>" + out.slice(i + esc(t).length);
    }
    return out;
  }

  const isFav = (raw) => favTags.some((t) => t.toLowerCase() === raw.toLowerCase());
  function deckRowHTML(dk, i) {
    const isOn = active === "deck:" + dk.did;
    const parts = dk.name.split("::");
    return `<div class="row deck${isOn ? " on" : ""}${i === kb ? " kb" : ""}" data-i="${i}" title="${esc(dk.name)}">
      <span class="ic">${I.deck}</span>
      <span class="txt"><span class="nm">${esc(parts[parts.length - 1])}</span>${parts.length > 1 ? `<span class="pth">${esc(parts.slice(0, -1).join(" › "))}</span>` : ""}</span>
      <span class="acts"><button data-act="add" title="Narrow the current search to this deck">+</button><button data-act="exclude" title="Exclude this deck">−</button></span>
      <span class="star on" data-act="fav" title="Remove from favorites">${I.star}</span>
    </div>`;
  }
  function rowHTML(n, i, toks, showPath) {
    const isOn = active && n.raw.toLowerCase() === active.toLowerCase();
    const fav = isFav(n.raw);
    return `<div class="row${isOn ? " on" : ""}${i === kb ? " kb" : ""}" data-i="${i}" title="${esc(n.raw)} · ${n.n} note${n.n === 1 ? "" : "s"}">
      <span class="ic">${n.kids.length ? I.folder : I.tag}</span>
      <span class="txt"><span class="nm">${hl(n.name, toks)}</span>${showPath && n.path ? `<span class="pth">${hl(n.path, toks)}</span>` : ""}</span>
      <span class="n">${fmt(n.n)}</span>
      <span class="acts"><button data-act="add" title="Narrow the current search to this tag">+</button><button data-act="exclude" title="Exclude this tag from the current search">−</button></span>
      <span class="star${fav ? " on" : ""}" data-act="fav" title="${fav ? "Remove from favorites" : "Add to favorites"}">${fav ? I.star : I.starO}</span>
      <span class="chev${n.kids.length ? "" : " none"}" data-act="open" title="Open">${I.chev}</span>
    </div>`;
  }

  function render(dir) {
    const toks = query.toLowerCase().split(/\s+/).filter(Boolean);
    find.classList.toggle("has", !!q.value);
    if (query) items = search(query);
    // breadcrumb
    if (query) {
      crumbs.innerHTML = `<span class="crumb cur">${items.length >= 150 ? "150+" : items.length} result${items.length === 1 ? "" : "s"}</span>`;
    } else {
      const chain = []; for (let n = at; n; n = n.parent) chain.unshift(n);
      let c = `<span class="back${at ? "" : " off"}" data-go="${at && at.parent ? esc(at.parent.raw) : ""}" title="Back">${I.back}</span>`;
      c += `<span class="crumb${at ? "" : " cur"}" data-go="">All Tags</span>`;
      for (const n of chain) c += `<span class="sep">›</span><span class="crumb${n === at ? " cur" : ""}" data-go="${esc(n.raw)}" title="${esc(n.raw)}">${esc(n.name)}</span>`;
      crumbs.innerHTML = c;
    }
    // rows
    let h = "";
    if (query) {
      h = items.length ? items.map((n, i) => rowHTML(n, i, toks, true)).join("") : `<div class="empty">No tags match “${esc(query)}”</div>`;
    } else {
      items = (at ? at.kids : roots).slice();
      if (!at) {
        const extra = [];
        const fTags = favTags.map((t) => nodes.get(t.toLowerCase())).filter(Boolean);
        if (favDecks.length || fTags.length) {
          h += `<div class="head">Favorites</div>`;
          for (const dk of favDecks) { h += deckRowHTML(dk, items.length + extra.length); extra.push(dk); }
          for (const n of fTags) { h += rowHTML(n, items.length + extra.length, [], true); extra.push(n); }
        }
        // your study resources (from Profile), found one level under the AnKing tree
        const best = new Map();
        if (resRoots.length) for (const n of flat) {
          if (n.depth === 2 && /^#?ak_/i.test(n.parts[0]) && resRoots.some((r) => r.toLowerCase() === n.parts[1].toLowerCase())) {
            const k = n.parts[1].toLowerCase();
            if (!best.has(k) || best.get(k).n < n.n) best.set(k, n);
          }
        }
        if (best.size) {
          h += `<div class="head">Your resources</div>`;
          for (const n of best.values()) { h += rowHTML(n, items.length + extra.length, [], false); extra.push(n); }
        }
        if (extra.length) h += `<div class="head">All Tags</div>`;
        items = items.concat(extra);
      }
      h += (at ? at.kids : roots).map((n, i) => rowHTML(n, i, [], false)).join("") || `<div class="empty">No tags yet</div>`;
    }
    list.innerHTML = h;
    if (dir && !reduce) list.animate([{ opacity: 0, transform: `translateX(${dir * 20}px)` }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
  }

  function openNode(n) { if (n && n.kids.length) { at = n; query = ""; q.value = ""; kb = -1; render(1); list.scrollTop = 0; } }
  function goTo(raw) {
    const dest = raw ? nodes.get(raw.toLowerCase()) : null;
    if (dest === at && !query) return;
    const dir = !dest || (at && at.raw.toLowerCase().startsWith(raw.toLowerCase() + "::")) ? -1 : 1;
    at = dest; query = ""; q.value = ""; kb = -1; render(dir); list.scrollTop = 0;
  }
  function show(n, mode) {
    if (!n) return;
    if (mode === "show") { active = n.raw; list.querySelectorAll(".row.on").forEach((r) => r.classList.remove("on"));
      list.querySelectorAll(".row").forEach((r) => { if (items[+r.dataset.i] === n) r.classList.add("on"); }); }
    lumenCmd("lumen:tagpane:go:" + JSON.stringify({ tag: n.raw, mode }));
  }

  /* mouse */
  list.addEventListener("click", (e) => {
    const r = e.target.closest(".row"); if (!r) return;
    const n = items[+r.dataset.i], act = e.target.closest("[data-act]")?.dataset.act;
    const isDeck = n && n.did !== undefined;
    if (act === "fav") {
      lumenCmd("lumen:tagpane:fav:" + JSON.stringify(isDeck ? { kind: "deck", id: n.did } : { kind: "tag", id: n.raw }));
      return;
    }
    const mode = act === "add" ? "add" : act === "exclude" ? "exclude" : "show";
    if (isDeck) {
      if (mode === "show") { active = "deck:" + n.did; list.querySelectorAll(".row.on").forEach((x) => x.classList.remove("on")); r.classList.add("on"); }
      lumenCmd("lumen:tagpane:deck:" + JSON.stringify({ did: n.did, mode }));
    } else if (act === "open") openNode(n);
    else show(n, mode);
  });
  list.addEventListener("dblclick", (e) => { const r = e.target.closest(".row"); if (r && !e.target.closest("[data-act]")) openNode(items[+r.dataset.i]); });
  crumbs.addEventListener("click", (e) => { const c = e.target.closest("[data-go]"); if (c) goTo(c.dataset.go); });
  $("x").addEventListener("click", () => { q.value = ""; query = ""; render(); q.focus(); });
  q.addEventListener("input", () => { query = q.value.trim(); kb = -1; render(); list.scrollTop = 0; });

  /* keyboard (optional) */
  function moveKb(i) {
    kb = Math.max(0, Math.min(items.length - 1, i));
    list.querySelectorAll(".row.kb").forEach((r) => r.classList.remove("kb"));
    const r = list.querySelector(`.row[data-i="${kb}"]`); if (r) { r.classList.add("kb"); r.scrollIntoView({ block: "nearest" }); }
  }
  q.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); moveKb(kb + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); moveKb(kb - 1); }
    else if (e.key === "Enter") { e.preventDefault(); show(items[Math.max(0, kb)], e.metaKey || e.ctrlKey ? "add" : e.altKey ? "exclude" : "show"); }
    else if (e.key === "ArrowRight" && kb >= 0 && q.selectionStart === q.value.length) { e.preventDefault(); openNode(items[kb]); }
    else if ((e.key === "ArrowLeft" && q.selectionStart === 0 && !q.value) || (e.key === "Backspace" && !q.value)) { if (at) { e.preventDefault(); goTo(at.parent ? at.parent.raw : ""); } }
  });
  function escape() { if (q.value) { q.value = ""; query = ""; render(); } else if (at) goTo(at.parent ? at.parent.raw : ""); }
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); escape(); } }, true);

  window.lumenTagPane = {
    escape,
    focus() { q.focus(); q.select(); },
    load(p) {
      for (const [k, v] of Object.entries(p.vars || {})) document.documentElement.style.setProperty("--t-" + k, v);
      document.documentElement.style.colorScheme = p.dark ? "dark" : "light";
      const keep = at ? at.raw : null;
      build(p.tags || []);
      favTags = p.favTags || []; favDecks = p.favDecks || []; resRoots = p.resources || []; active = p.active || active;
      at = keep ? nodes.get(keep.toLowerCase()) || null : null;
      const top = list.scrollTop;
      render();
      list.scrollTop = top;
    },
  };
  lumenCmd("lumen:tagpane:ready");
}
if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
