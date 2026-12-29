(function () {
  const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);

  function siteCode() {
    const cfg = window.SITE_CONFIG || {};
    return String(cfg.goatcounterCode || "").trim();
  }

  function isLocal() {
    if (location.protocol === "file:") return true;
    return LOCAL_HOSTS.has(location.hostname);
  }

  function enabled() {
    return Boolean(siteCode()) && !isLocal();
  }

  function eventName(parts) {
    return parts
      .map((p) => String(p || "").replace(/\s+/g, " ").trim())
      .filter(Boolean)
      .join(" · ");
  }

  function track(name, title) {
    if (!enabled()) return;
    const path = eventName([name]);
    if (!path) return;
    const send = function () {
      if (window.goatcounter && typeof window.goatcounter.count === "function") {
        window.goatcounter.count({
          path: path,
          title: title || path,
          event: true,
        });
      }
    };
    if (window.goatcounter && window.goatcounter.count) send();
    else window.addEventListener("load", send, { once: true });
  }

  function bindClicks(root) {
    (root || document).addEventListener("click", function (ev) {
      const el = ev.target.closest("[data-gc-event]");
      if (!el) return;
      track(el.getAttribute("data-gc-event"), el.getAttribute("data-gc-title") || el.getAttribute("data-gc-event"));
    });
  }

  function loadCounter() {
    if (!enabled()) return;
    if (document.querySelector("script[data-goatcounter]")) return;
    const s = document.createElement("script");
    s.async = true;
    s.src = "https://gc.zgo.at/count.js";
    s.dataset.goatcounter = "https://" + siteCode() + ".goatcounter.com/count";
    document.head.appendChild(s);
  }

  window.BoanAnalytics = {
    siteCode,
    isLocal,
    enabled,
    eventName,
    track,
    bindClicks,
    loadCounter,
  };
})();
