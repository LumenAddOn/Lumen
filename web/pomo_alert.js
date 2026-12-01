/* End-of-block card with a soft two-note chime. Self-contained (works on any page). */
(function () {
  window.lumenPomoAlert = function (o) {
    document.querySelectorAll(".lumen-pomo-alert").forEach((n) => n.remove());
    const root = document.createElement("div");
    root.className = "lumen-pomo-alert";
    root.innerHTML = `<style>
      .lumen-pomo-alert { position: fixed; inset: 0; z-index: 2147483600; display: grid; place-items: center; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", system-ui, sans-serif; }
      .lumen-pomo-alert .s { position: absolute; inset: 0; background: rgba(8,10,20,.35); backdrop-filter: blur(4px); opacity: 0; transition: opacity 240ms ease; }
      .lumen-pomo-alert .c { position: relative; width: min(360px, 88vw); padding: 22px 22px 18px; border-radius: 22px; text-align: center; color: var(--l-text, #15161a);
        background: var(--l-glass-thick, rgba(255,255,255,.92)); border: 1px solid var(--l-border, transparent);
        -webkit-backdrop-filter: var(--l-glass-blur-thick, blur(20px) saturate(180%)); backdrop-filter: var(--l-glass-blur-thick, blur(20px) saturate(180%));
        box-shadow: var(--l-glass-shadow-lg, 0 24px 60px rgba(0,0,0,.3));
        transform: translateY(12px) scale(.96); opacity: 0; transition: transform 420ms cubic-bezier(.2,1,.3,1), opacity 220ms ease; }
      .lumen-pomo-alert.in .s, .lumen-pomo-alert.in .c { opacity: 1; } .lumen-pomo-alert.in .c { transform: none; }
      .lumen-pomo-alert .e { font-size: 34px; } .lumen-pomo-alert h3 { margin: 6px 0 4px; font-size: 19px; letter-spacing: -0.015em; }
      .lumen-pomo-alert p { margin: 0 0 16px; font-size: 14px; color: var(--l-text-2, #5b5d66); }
      .lumen-pomo-alert .b { display: flex; gap: 8px; justify-content: center; }
      .lumen-pomo-alert button { all: unset; padding: 9px 16px; border-radius: 999px; font-weight: 600; font-size: 13.5px; cursor: default;
        background: color-mix(in srgb, var(--l-text, #000) 7%, transparent); color: var(--l-text, #15161a); }
      .lumen-pomo-alert button.p { background: var(--l-accent, #0a84ff); color: var(--l-accent-ink, #fff); }
      .lumen-pomo-alert button:active { transform: scale(.95); }
    </style><div class="s"></div><div class="c"><div class="e">${o.title.startsWith("Nice") ? "☕️" : "🎯"}</div><h3></h3><p></p>
      <div class="b"><button class="x"></button><button class="p"></button></div></div>`;
    root.querySelector("h3").textContent = o.title;
    root.querySelector("p").textContent = o.body;
    root.querySelector("button.p").textContent = o.primary;
    root.querySelector("button.x").textContent = o.secondary;
    document.body.appendChild(root);
    requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add("in")));
    const close = () => { root.classList.remove("in"); setTimeout(() => root.remove(), 260); };
    const cmd = (c) => window.pycmd && pycmd(c);
    root.querySelector("button.p").onclick = () => { cmd("lumen:pomo:alert:primary"); close(); };
    root.querySelector("button.x").onclick = () => { cmd("lumen:pomo:alert:secondary"); close(); };
    root.querySelector(".s").onclick = close;
    // a soft two-note chime, on the same frame the card appears
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      [[660, 0], [880, 0.16]].forEach(([f, t]) => {
        const o2 = ac.createOscillator(), g = ac.createGain();
        o2.type = "sine"; o2.frequency.value = f; o2.connect(g); g.connect(ac.destination);
        const s0 = ac.currentTime + t;
        g.gain.setValueAtTime(0, s0); g.gain.linearRampToValueAtTime(0.12, s0 + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, s0 + 0.9);
        o2.start(s0); o2.stop(s0 + 1);
      });
    } catch (e) {}
  };
})();
