// Shared helpers: theme toggle, data loading, formatting, tooltip.
(function () {
  "use strict";

  // ---------- theme (system -> light -> dark), remembered per browser
  var KEY = "rang-theme";
  function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function apply(t) {
    if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
    else document.documentElement.removeAttribute("data-theme");
  }
  apply(stored());

  var ICONS = {
    system: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
    light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
  };
  function initToggle() {
    var btn = document.getElementById("theme");
    if (!btn) return;
    var order = ["system", "light", "dark"];
    function paint() {
      var cur = stored() || "system";
      btn.innerHTML = ICONS[cur];
      btn.setAttribute("aria-label", "Theme: " + cur + " (click to change)");
      btn.title = "Theme: " + cur;
    }
    btn.addEventListener("click", function () {
      var cur = stored() || "system";
      var next = order[(order.indexOf(cur) + 1) % order.length];
      try { if (next === "system") localStorage.removeItem(KEY); else localStorage.setItem(KEY, next); } catch (e) {}
      apply(next === "system" ? null : next);
      paint();
    });
    paint();
  }

  // ---------- helpers
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function money(v, unit) {
    if (v == null) return "–";
    if (unit === "weeks") return String(v);
    return "S$" + Number(v).toLocaleString("en-SG", { maximumFractionDigits: 0 });
  }
  function range(lo, hi, unit) {
    if (lo == null && hi == null) return "–";
    if (lo == null) return "up to " + money(hi, unit);
    if (hi == null) return money(lo, unit) + "+";
    return lo === hi ? money(lo, unit) : money(lo, unit) + "–" + money(hi, unit).replace("S$", "");
  }
  var VERDICT = {
    correct: "Correct",
    off: "Off",
    missed_caveat: "Missed caveat",
    unit_mismatch: "Unit mismatch"
  };
  function vtag(v) {
    if (!v) return "";
    return '<span class="vtag ' + esc(v) + '"><i class="sw v-' + esc(v) + '"></i>' + esc(VERDICT[v] || v) + "</span>";
  }
  var SOURCE = { own_site: "firm's own site", directory: "directory", media: "blog / media", government: "government", unknown: "unclear" };
  var CLASS = { firm_site: "firm site", directory: "directory", media: "media / blog", government: "government", unclassified: "other" };

  function loadData() {
    return fetch("data/audit.json", { cache: "force-cache" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  // ---------- tooltip: any element with data-tip gets one (HTML is pre-escaped by the caller)
  function initTips() {
    var tip = document.createElement("div");
    tip.className = "tip";
    tip.setAttribute("role", "tooltip");
    document.body.appendChild(tip);
    function show(el, x, y) {
      tip.innerHTML = el.getAttribute("data-tip");
      tip.classList.add("on");
      var w = tip.offsetWidth, h = tip.offsetHeight;
      var left = Math.min(Math.max(8, x + 12), window.innerWidth - w - 8);
      var top = y + 16 + h > window.innerHeight ? y - h - 12 : y + 16;
      tip.style.left = left + "px";
      tip.style.top = top + "px";
    }
    document.addEventListener("pointermove", function (e) {
      var el = e.target.closest && e.target.closest("[data-tip]");
      if (el) show(el, e.clientX, e.clientY); else tip.classList.remove("on");
    });
    document.addEventListener("focusin", function (e) {
      var el = e.target.closest && e.target.closest("[data-tip]");
      if (!el) return;
      var r = el.getBoundingClientRect();
      show(el, r.left, r.bottom);
    });
    document.addEventListener("focusout", function () { tip.classList.remove("on"); });
    window.addEventListener("scroll", function () { tip.classList.remove("on"); }, { passive: true });
  }

  document.addEventListener("DOMContentLoaded", function () { initToggle(); initTips(); });

  window.Rang = { esc: esc, money: money, range: range, vtag: vtag, VERDICT: VERDICT, SOURCE: SOURCE, CLASS: CLASS, loadData: loadData };
})();
