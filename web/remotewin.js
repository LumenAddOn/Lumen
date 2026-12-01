/* The Physical remote window (remote_window.py): a title, one line on what works already, and the remote
   button settings (web/remote_setup.js), which ask remote_input.py for their data themselves. */
(function () {
  if (window.lumenRemoteWin) return;
  function start() {
    const root = document.body;
    root.innerHTML = `<main class="rw">
        <header class="rw-h">
          <div class="rw-ic" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <rect x="7" y="2.5" width="10" height="19" rx="5"/><circle cx="12" cy="8.2" r="2.3"/><path d="M10.2 14.2h3.6M10.2 17.4h3.6"/></svg></div>
          <div><h1>Physical remote</h1>
          <p class="rw-lead">A game controller, clicker or Bluetooth remote, like the Anki remotes sold online.</p></div>
        </header>
        <div id="rm"></div>
      </main>`;
    if (window.lumenRemoteSetup) lumenRemoteSetup.mount(document.getElementById("rm"), null, {});
  }
  window.lumenRemoteWin = { start };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
