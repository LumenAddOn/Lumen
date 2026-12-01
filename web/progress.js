/* Lumen: one small glass capsule at the bottom of the review screen, just above the answer buttons:
     [ progress bar · 58 left ] | [ ▂▄▆█ High yield ]
   The bar (optional: Customize ▸ Studying ▸ "Progress bar instead of card counts"): what you've done this
   session (grey), then what's left: new cards (blue), learning (red), reviews (green), each as wide as its
   share. The yield part (from the card's tags, when it has one): one to four bars in plain ink, so no
   colour means two things. Point at (or Tab to) either part for one glass tip with the details.
   Python calls lumenProgress.set({new, learn, review, done, cur}) after every question (progress.py) and
   lumenYield.set({level, label, tag}) for each card (yields.py).
   In a cram session a "Cram" chip leads the capsule (with today's a/b when the bar is on), and the first
   cram question ever shows a short note with "Got it": lumenProgress.cram({on, done, quota, intro, count})
   from cram.py, on every question, whether or not the bar is on. */
(function () {
  if (window.lumenProgress) return;
  const root = document.documentElement;
  const KINDS = [["done", "d"], ["new", "n"], ["learn", "l"], ["review", "r"]];
  const LEFT = [["new", "n", "new"], ["learn", "l", "learning"], ["review", "r", "review"]];   // in Anki's queue order (cur)
  const GAP = 1.5;   // px between kinds
  const fmt = (x) => x.toLocaleString();
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs ? lumenMs(x) : x);
  let cap = null, sep = null, bar = null, track = null, count = null, pill = null, tip = null, tipFor = null, d = null, y = null, drawn = false;
  let chip = null, cr = null, note = null, gotIt = false, watch = null;

  /* ------------------------------------------------------------ the capsule */
  function capsule() {
    if (cap && cap.isConnected) return cap;
    cap = document.createElement("div");
    cap.className = "lr";
    cap.hidden = true;
    sep = document.createElement("i");
    sep.className = "lr-sep";
    sep.setAttribute("aria-hidden", "true");
    cap.appendChild(sep);
    tip = document.createElement("div");
    tip.className = "lr-tip";
    tip.setAttribute("aria-hidden", "true");
    document.body.append(cap, tip);
    addEventListener("blur", hide);
    addEventListener("resize", () => { hide(); if (d) draw(true); });
    // a theme change restyles this page in place (lumenSetTheme, a picture's tokens, Anki's own light/dark), with
    // the card still on screen: the capsule's light or dark (its shadows and colours) follows it at once
    if (!watch) {
      watch = new MutationObserver(scheme);
      watch.observe(root, { attributes: true, attributeFilter: ["class", "data-lumen-theme"] });
    }
    watch.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    return cap;
  }
  // light or dark, from the page's colour scheme (System in dark mode keeps its own on body)
  function scheme() {
    const s = getComputedStyle(document.body).colorScheme || getComputedStyle(root).colorScheme || "";
    const dk = s.includes("dark");
    if (root.classList.contains("lumen-lr-dk") !== dk) root.classList.toggle("lumen-lr-dk", dk);
  }
  function part(el, kind) {   // point at it or Tab to it: the tip opens from it
    el.tabIndex = 0;
    el.addEventListener("mouseenter", () => show(kind));
    el.addEventListener("mouseleave", hide);
    el.addEventListener("focus", () => show(kind));
    el.addEventListener("blur", hide);
  }
  // shows what it holds; materialises (scale + blur + fade) the first time, rather than just appearing
  function settle() {
    if (!cap) return;
    const p = !!(bar && d), q = !!(pill && y), c = !!(chip && cr);
    if (bar) bar.hidden = !p;
    if (pill) pill.hidden = !q;
    if (chip) { chip.hidden = !c; chip.classList.toggle("solo", c && !p && !q); }
    sep.hidden = !(p && q);
    const was = cap.hidden;
    cap.hidden = !(p || q || c);
    if (c) paintChip();
    if (root.classList.contains("lumen-rbot") !== !cap.hidden) {
      root.classList.toggle("lumen-rbot", !cap.hidden);
      window.lumenFitCard && window.lumenFitCard();   // its room under the card (lumen.js)
    }
    scheme();
    if (was && !cap.hidden && !reduce())
      cap.animate([{ opacity: 0, transform: "translateX(-50%) translateY(4px) scale(.96)", filter: "blur(4px)" },
                   { opacity: 1, transform: "translateX(-50%)", filter: "blur(0)" }],
                  { duration: ms(320), easing: "cubic-bezier(.2,.9,.3,1)" });
    if (cap.hidden) hide();
  }

  /* ------------------------------------------------------------ progress */
  function build() {
    capsule();
    bar = document.createElement("div");
    bar.className = "lp";
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-label", "Study progress");
    bar.innerHTML = `<div class="lp-t">${KINDS.map(([, c]) => `<i class="${c}"></i>`).join("")}</div><span class="lp-c"></span>`;
    track = bar.firstChild;
    count = bar.lastChild;
    if (chip && chip.parentNode === cap) chip.after(bar); else cap.prepend(bar);   // (the Cram chip leads)
    part(bar, "progress");
  }
  // whole px, so every edge is crisp; a kind with any cards keeps a sliver you can see
  function widths() {
    const W = track.clientWidth, left = d.new + d.learn + d.review, total = left + d.done;
    const w = { done: W, new: 0, learn: 0, review: 0 };
    if (!left) return w;
    let big = "done", sum = 0;
    for (const [k] of KINDS) {
      w[k] = d[k] ? Math.max(4, Math.round((d[k] / total) * W)) : 0;
      sum += w[k];
      if (w[k] > w[big]) big = k;
    }
    w[big] = Math.max(0, w[big] - (sum - W));   // rounding and slivers come out of the widest part
    return w;
  }
  // each kind is a 1px strip moved and stretched with transform only (the compositor does the work)
  function draw(still) {
    const w = widths();
    bar.classList.toggle("still", !!still || reduce());
    let x = 0, last = -1;
    KINDS.forEach(([k], i) => { if (w[k]) last = i; });
    KINDS.forEach(([k], i) => {
      const gap = i === last ? 0 : GAP;
      track.children[i].style.transform = `translateX(${x}px) scaleX(${Math.max(0, w[k] - gap)})`;
      x += w[k];
    });
    if (still) { void bar.offsetWidth; bar.classList.remove("still"); }   // in place at once, not grown in
  }
  const cards = (n) => `${fmt(n)} card${n === 1 ? "" : "s"} left`;
  function summary() {
    const left = d.new + d.learn + d.review;
    const kinds = LEFT.filter(([k]) => d[k]).map(([k, , label]) => `${fmt(d[k])} ${label}`).join(", ");
    return (left ? `${cards(left)}: ${kinds}.` : "All done.") + (d.done ? ` ${fmt(d.done)} done.` : "");
  }
  function set(data) {
    if (!document.body) return void document.addEventListener("DOMContentLoaded", () => set(data), { once: true });
    const n = (x) => Math.max(0, Math.round(+x) || 0);
    d = { done: n(data.done), new: n(data.new), learn: n(data.learn), review: n(data.review), cur: data.cur };
    if (!bar || !bar.isConnected) { drawn = false; build(); }
    root.classList.add("lumen-progress");
    settle();
    draw(!drawn);
    drawn = true;
    const left = d.new + d.learn + d.review;
    count.textContent = left ? `${fmt(left)} left` : "All done";   // the one number that says what the bar is
    bar.setAttribute("aria-valuemin", "0");
    bar.setAttribute("aria-valuemax", String(left + d.done));
    bar.setAttribute("aria-valuenow", String(d.done));
    bar.setAttribute("aria-valuetext", summary());
    if (tipFor === "progress") fill("progress");   // answered while you're pointing at it
  }
  function clear() {
    root.classList.remove("lumen-progress");
    d = null;
    drawn = false;
    if (bar) { bar.remove(); bar = null; }
    settle();
  }
  /* ------------------------------------------------------------ cram practice */
  function paintChip() {
    const n = chip.querySelector(".lc-n"), withBar = !!(bar && d);
    n.hidden = !(withBar && cr.quota);
    n.textContent = `${fmt(Math.min(cr.done, cr.quota))}/${fmt(cr.quota)}`;
    chip.setAttribute("aria-label", "Cram practice" + (cr.quota ? `, ${fmt(Math.min(cr.done, cr.quota))} of ${fmt(cr.quota)} today` : ""));
    if (tipFor === "cram") fill("cram");
  }
  function cram(data) {
    if (!document.body) return void document.addEventListener("DOMContentLoaded", () => cram(data), { once: true });
    const n = (x) => Math.max(0, Math.round(+x) || 0);
    cr = data && data.on ? { done: n(data.done), quota: n(data.quota), count: !!data.count } : null;
    if (cr && (!chip || !chip.isConnected)) {
      capsule();
      chip = document.createElement("div");
      chip.className = "lc";
      chip.setAttribute("role", "img");
      chip.innerHTML = `<i class="lc-dot" aria-hidden="true"></i><span>Cram</span><span class="lc-n" hidden></span>`;
      cap.insertBefore(chip, cap.firstChild);
      part(chip, "cram");
    }
    root.classList.toggle("lumen-cram", !!cr);
    settle();
    if (cr && data.intro && !gotIt) showNote(cr.count); else hideNote();
  }
  // the one-time note: a small glass card above the capsule (it never takes the focus: your keys still answer)
  function showNote(count) {
    if (note && note.isConnected) return;
    note = document.createElement("div");
    note.className = "lc-note";
    note.setAttribute("role", "note");
    note.setAttribute("aria-live", "polite");
    note.innerHTML = `<p>This is practice. Your answers decide when a card comes back today, nothing more.${count ? " After your exam, FSRS learns from how you did." : ""}</p><button type="button">Got it</button>`;
    document.body.appendChild(note);
    note.querySelector("button").addEventListener("click", () => {
      gotIt = true;
      (window.lumenCmd || window.pycmd)("lumen:cram:gotit");
      hideNote();
    });
    if (!reduce()) note.animate([{ opacity: 0, transform: "translateX(-50%) translateY(6px) scale(.97)", filter: "blur(3px)" },
      { opacity: 1, transform: "translateX(-50%)", filter: "blur(0)" }], { duration: ms(360), easing: "cubic-bezier(.2,.9,.3,1)" });
  }
  function hideNote() {
    if (!note) return;
    const el = note; note = null;
    if (reduce()) { el.remove(); return; }
    el.style.pointerEvents = "none";
    el.animate([{ opacity: 1, transform: "translateX(-50%)" }, { opacity: 0, transform: "translateX(-50%) translateY(6px) scale(.97)" }],
      { duration: ms(200), easing: "ease-in", fill: "forwards" }).onfinish = () => el.remove();
  }
  window.lumenProgress = { set, clear, cram };

  /* ------------------------------------------------------------ how high-yield this card is */
  function setYield(v) {
    if (!document.body) return void document.addEventListener("DOMContentLoaded", () => setYield(v), { once: true });
    const lv = v && +v.level;
    y = lv ? { level: lv, label: v.label || "", tag: v.tag || "" } : null;
    if (y) {
      if (!pill || !pill.isConnected) {
        capsule();
        pill = document.createElement("div");
        pill.className = "ly";
        pill.setAttribute("role", "img");
        cap.appendChild(pill);
        part(pill, "yield");
      }
      pill.innerHTML = `<span class="ly-b" aria-hidden="true">${[1, 2, 3, 4].map((i) => `<i class="${i <= lv ? "on" : ""}"></i>`).join("")}</span><span class="ly-t"></span>`;
      pill.querySelector(".ly-t").textContent = y.label;
      pill.dataset.level = String(lv);
      pill.setAttribute("aria-label", `${y.label}, from the tag ${y.tag}`);
    }
    settle();
    if (tipFor === "yield") { if (y) fill("yield"); else hide(); }
  }
  window.lumenYield = { set: setYield, clear: () => setYield(null) };

  /* ------------------------------------------------------------ one tip for both parts */
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function fill(kind) {
    if (kind === "progress" && d) {
      const left = d.new + d.learn + d.review, cur = LEFT[d.cur] ? LEFT[d.cur][0] : "";
      tip.innerHTML = `<b>${left ? cards(left) : "All done"}</b><i class="sep"></i>`
        + LEFT.map(([k, c, label]) => `<span class="k ${c}${k === cur ? " cur" : ""}${d[k] ? "" : " zero"}"><i></i><em>${fmt(d[k])}</em>&nbsp;${label}</span>`).join("")
        + (d.done ? `<i class="sep"></i><span class="k dn"><i></i><em>${fmt(d.done)}</em>&nbsp;done</span>` : "");
    } else if (kind === "cram" && cr) {
      tip.innerHTML = `<b>Cram practice</b><i class="sep"></i><span>When cards are next due doesn't change while you cram.</span>`
        + (cr.quota ? `<i class="sep"></i><span><em>${fmt(Math.min(cr.done, cr.quota))}</em> of ${fmt(cr.quota)} today</span>` : "");
    } else if (kind === "yield" && y) {
      const path = y.tag.split("::").map((x) => x.replace(/^[#^!]+/, "")).filter(Boolean), short = path.slice(-2).join(" › ");   // AnKing's sort marks (^, #, !) dropped
      tip.innerHTML = `<b>${esc(y.label)}</b><i class="sep"></i><span>From your tag <em>${esc(path.length > 2 ? "… › " + short : short)}</em></span>`;
    }
  }
  function show(kind) {
    const from = kind === "progress" ? bar : kind === "cram" ? chip : pill;
    if (!from || from.hidden || (kind === "progress" ? !d : kind === "cram" ? !cr : !y)) return;
    tipFor = kind;
    fill(kind);
    const r = from.getBoundingClientRect(), c = cap.getBoundingClientRect();
    const half = tip.offsetWidth / 2 + 8, vw = document.documentElement.clientWidth;
    tip.style.left = Math.round(Math.min(Math.max(r.left + r.width / 2, half), vw - half)) + "px";   // opens from the part you're on, inside the window
    tip.style.top = Math.round(c.top - 8 - 30) + "px";
    tip.classList.add("on");
  }
  function hide() { tipFor = null; if (tip) tip.classList.remove("on"); }
})();
