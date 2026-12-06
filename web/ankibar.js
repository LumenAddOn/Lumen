/* Anki's own look, with Lumen's tools (Tools > Lumen > Look): the little Anki's own top bar needs for Lumen's links
   among its own (topbar.py on_links): messages to Lumen, and the study timer's link (its time, and its menu). */
(function () {
  // Anki defines pycmd() once its web channel is up, which can be after this runs: messages wait for it.
  window.lumenCmd = window.lumenCmd || function (msg) {
    if (typeof window.pycmd === "function") return window.pycmd(msg);
    setTimeout(() => window.lumenCmd(msg), 25);
  };
  const fmt = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

  // The study timer's link: "Timer" while it's idle, the time left while it runs (Break and the time on a break),
  // dimmed while it's paused. Hidden while the timer is off (Customize > Study timer).
  window.lumenPomoChip = function (st) {
    const el = document.getElementById("lumen_pomo");
    if (!el) return;
    if (!st.enabled) { el.style.display = "none"; return; }
    el.style.display = "";
    const brk = st.phase !== "work";
    const idle = !st.running && st.remaining >= st.total && !brk;
    el.classList.toggle("run", !!st.running);
    el.classList.toggle("paused", !idle && !st.running);
    const word = el.querySelector("span") || el;
    if (idle) {
      word.textContent = "Timer";
      el.title = "Study timer: click for options";
      el.setAttribute("aria-label", "Study timer");
      return;
    }
    word.textContent = (brk ? "Break " : "") + fmt(st.remaining);
    el.setAttribute("aria-label", `Study timer: ${brk ? "break, " : ""}${fmt(st.remaining)} left${st.running ? "" : ", paused"}`);
    el.title = `${st.label}: ${fmt(st.remaining)} left${st.running ? "" : " (paused)"} · click for options`;
  };

  // its menu drops from it, in the page below (pomodoro.open_menu; web/timermenu.js on Anki's own pages)
  window.lumenPomoMenu = function (chip) {
    const r = chip.getBoundingClientRect();
    lumenCmd("lumen:pomo:menu:" + Math.round(r.right) + ":" + Math.round(r.left));
    return false;
  };

  function ready() { if (document.getElementById("lumen_pomo")) lumenCmd("lumen:pomo:ready"); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready); else ready();
})();
