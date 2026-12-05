// The one place to set the live demo link. Used by index.html and deck/index.html.
// When the hosted app is ready, replace the URL below (or open any page with ?live=https://...).
window.DRAWBRIDGE_LIVE_URL = "https://egornikot-bridge-triage-agent-drawbridgeapp-hk9qjx.streamlit.app/";
(function () {
  var q = new URLSearchParams(location.search).get("live");
  if (q && /^https?:\/\//.test(q)) window.DRAWBRIDGE_LIVE_URL = q;
  function apply() {
    var url = window.DRAWBRIDGE_LIVE_URL, host = url.replace(/^https?:\/\//, "").replace(/\/$/, "");
    document.querySelectorAll("a[data-live]").forEach(function (a) {
      a.href = url;
      var l = a.querySelector("[data-live-host]"); if (l) l.textContent = /localhost/.test(host) ? host : "live app";
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply); else apply();
})();
