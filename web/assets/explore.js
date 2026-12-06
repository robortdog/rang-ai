// Answer explorer: question list on the left, one question's three answers on the right.
// URL hash: #R02 (question) or #R02-2 (question + answer).
(function () {
  "use strict";
  var R = window.Rang, esc = R.esc;
  var $ = function (id) { return document.getElementById(id); };
  var D, byQ = {}, filter = "all", term = "";

  var SHORT = { R01: "4-room resale, no budget", R02: "BTO designer under $50,000", R03: "Asks for transparent pricing (circular)", R04: "Built-in wardrobes", R05: "Bathroom contractor" };

  R.loadData().then(function (d) {
    D = d;
    d.answers.forEach(function (a) { (byQ[a.qid] = byQ[a.qid] || []).push(a); });
    document.querySelectorAll(".seg-ctl button").forEach(function (b) {
      b.addEventListener("click", function () {
        filter = b.getAttribute("data-f");
        document.querySelectorAll(".seg-ctl button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
        paintList();
      });
    });
    $("search").addEventListener("input", function (e) { term = e.target.value.trim().toLowerCase(); paintList(); });
    window.addEventListener("hashchange", route);
    route();
  }).catch(function (e) {
    $("detail").innerHTML = '<div class="card"><p class="empty">Could not load the audit data (' + esc(e.message) + ").</p></div>";
  });

  function parseHash() {
    var m = /^#?([PR]\d{2})(?:-(\d))?$/.exec(decodeURIComponent(location.hash));
    return m && byQ[m[1]] ? { qid: m[1], rep: m[2] ? +m[2] : 1 } : { qid: "R02", rep: 1 };
  }
  function route() {
    var h = parseHash();
    paintList(h.qid);
    paintDetail(h.qid, h.rep);
  }

  function haystack(q) {
    var parts = [q.id, q.question, q.rule];
    (byQ[q.id] || []).forEach(function (a) {
      a.firms.forEach(function (f) { parts.push(f.name); });
      a.citations.forEach(function (c) { parts.push(c.domain); });
    });
    return parts.join(" ").toLowerCase();
  }

  function paintList(active) {
    active = active || parseHash().qid;
    // Recommendation questions first: they carry the main finding.
    var qs = D.questions.slice().sort(function (a, b) { return (a.type === "recommend" ? 0 : 1) - (b.type === "recommend" ? 0 : 1); }).filter(function (q) {
      return (filter === "all" || q.type === filter) && (!term || haystack(q).indexOf(term) !== -1);
    });
    $("qlist").innerHTML = qs.length ? qs.map(function (q) {
      var ans = byQ[q.id] || [], meta;
      if (q.type === "price") {
        meta = '<span class="dots" aria-label="verdicts: ' + ans.map(function (a) { return R.VERDICT[a.price.verdict]; }).join(", ") + '">' +
          ans.map(function (a) { return '<i class="v-' + esc(a.price.verdict) + '"></i>'; }).join("") + "</span>";
      } else {
        var n = ans.reduce(function (s, a) { return s + a.firms.length; }, 0);
        meta = '<span class="cnt">' + n + " firm" + (n === 1 ? "" : "s") + "</span>";
      }
      return '<li><button type="button" data-q="' + q.id + '"' + (q.id === active ? ' aria-current="true"' : "") + '><span class="qid">' + q.id +
        "</span><span>" + esc(q.question) + "</span>" + meta + "</button></li>";
    }).join("") : '<li class="empty" style="padding:12px">No question matches.</li>';
    var cur = $("qlist").querySelector('[aria-current="true"]');
    if (cur && window.innerWidth >= 900) {
      var list = $("qlist"), top = cur.offsetTop - list.offsetTop;
      if (top < list.scrollTop || top > list.scrollTop + list.clientHeight - 40) list.scrollTop = top - 8;
    }
    $("qlist").querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        location.hash = b.getAttribute("data-q");
        if (window.innerWidth < 900) $("detail").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
  }

  function md(text) {
    var html = window.marked ? window.marked.parse(text, { gfm: true, breaks: false }) : "<pre>" + esc(text) + "</pre>";
    var clean = window.DOMPurify ? window.DOMPurify.sanitize(html, { FORBID_TAGS: ["img", "style", "form", "input"] }) : esc(text);
    var box = document.createElement("div");
    box.innerHTML = clean;
    box.querySelectorAll("a").forEach(function (a) {
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noopener noreferrer nofollow");
      try { var u = new URL(a.href); u.searchParams.delete("utm_source"); a.href = u.toString(); } catch (e) {}
    });
    return box.innerHTML;
  }

  function paintDetail(qid, rep) {
    var q = D.questions.filter(function (x) { return x.id === qid; })[0];
    var ans = byQ[qid];
    var a = ans.filter(function (x) { return x.repeat === rep; })[0] || ans[0];
    var isPrice = q.type === "price";
    var out = [];

    // ---- question card
    var kv = isPrice
      ? '<span>Reference <b>' + esc(R.range(q.ref_low, q.ref_high, q.ref_unit)) + "</b> " + esc(q.ref_unit) + "</span><span>Rule <b>" + esc(q.rule) + "</b></span>"
      : "<span>Recommendation question · " + esc(SHORT[qid] || "") + "</span>";
    var summary = "";
    if (isPrice) {
      summary = '<div class="table-wrap" style="margin-top:16px"><table><thead><tr><th>Answer</th><th>AI headline range</th><th>Verdict</th><th>Note</th></tr></thead><tbody>' +
        ans.map(function (x) {
          return "<tr><td>" + x.repeat + "</td><td class=\"mono\">" + esc(R.range(x.price.ai_low, x.price.ai_high, q.ref_unit)) + "</td><td>" + R.vtag(x.price.verdict) +
            (x.price.hand_verdict && x.price.hand_verdict !== x.price.verdict ? '<br><span class="small muted">hand check: ' + esc(R.VERDICT[x.price.hand_verdict]) + "</span>" : "") +
            '</td><td class="small muted">' + esc(x.price.note || "") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    } else {
      summary = firmMatrix(ans);
    }
    out.push('<div class="card"><div class="kv"><span class="mono" style="color:var(--accent-ink);font-weight:600">' + qid + "</span>" + kv + '</div><h1 class="q-title">' + esc(q.question) + "</h1>" + summary + "</div>");

    // ---- answer card
    var tabs = '<div class="tabs" role="tablist">' + ans.map(function (x) {
      var badge = isPrice ? '<i class="sw v-' + esc(x.price.verdict) + '" style="border-radius:50%"></i>' : '<span class="small muted">' + x.firms.length + " firms</span>";
      return '<button type="button" role="tab" aria-selected="' + (x === a) + '" data-r="' + x.repeat + '">Answer ' + x.repeat + " " + badge + "</button>";
    }).join("") + "</div>";

    var firms = a.firms.length ? '<div class="firm-list">' + a.firms.map(function (f) {
      return '<div class="firm"><div class="fn">' + esc(f.name) + (f.price_reason ? ' <span class="tag accent">cites published price</span>' : "") +
        (f.price_source ? ' <span class="tag">price from ' + esc(R.SOURCE[f.price_source] || f.price_source) + "</span>" : "") + "</div><p>" + esc(f.reason) + "</p>" +
        (f.domains.length ? '<p class="small muted mono">' + f.domains.map(esc).join(" · ") + "</p>" : "") + "</div>";
    }).join("") + "</div>" : '<p class="empty">' + (isPrice ? "Price question: no firm recommendations expected." : "This answer named no firms.") + "</p>";

    var cites = a.citations.length ? '<ul class="cites">' + a.citations.map(function (c) {
      var cls = D.domain_classes[c.domain] || "unclassified";
      return '<li><span class="tag cls-' + esc(cls) + '">' + esc(R.CLASS[cls] || cls) + '</span><a href="' + esc(c.url) + '" target="_blank" rel="noopener noreferrer nofollow">' + esc(c.title || c.url) + '</a></li>';
    }).join("") + "</ul>" : '<p class="empty">No citations.</p>';

    var citedSet = {};
    a.citations.forEach(function (c) { citedSet[c.domain] = 1; });
    var notCited = a.consulted.filter(function (c) { return !citedSet[c.domain]; });
    var consulted = notCited.length ? '<div class="chips">' + notCited.map(function (c) {
      var cls = D.domain_classes[c.domain] || "unclassified";
      return '<span class="tag mono cls-' + esc(cls) + '" title="' + esc(R.CLASS[cls] || cls) + '">' + esc(c.domain) + (c.n > 1 ? " ×" + c.n : "") + "</span>";
    }).join("") + "</div>" : '<p class="empty">Every consulted domain was cited.</p>';

    out.push('<div class="card">' + tabs +
      '<div class="grid2" style="gap:20px"><div><h4 class="lbl">' + (isPrice ? "Firms named" : "Firms recommended, and why") + "</h4>" + firms +
      '<h4 class="lbl" style="margin-top:20px">Cited sources (' + a.citations.length + ")</h4>" + cites +
      '<h4 class="lbl" style="margin-top:20px">Consulted but not cited (' + notCited.length + ' domains)</h4>' + consulted + "</div>" +
      '<div><h4 class="lbl">Full answer</h4><div class="answer answer-box" id="answer-text">' + md(a.answer) + "</div>" +
      '<p class="note">Answer text as returned by the API (<code>gpt-5.4-mini</code>, web search). Links open the cited page.</p></div></div></div>');

    $("detail").innerHTML = out.join("");
    $("detail").querySelectorAll("[data-r]").forEach(function (b) {
      b.addEventListener("click", function () { history.replaceState(null, "", "#" + qid + "-" + b.getAttribute("data-r")); paintDetail(qid, +b.getAttribute("data-r")); });
    });
    document.title = qid + " · Answer Explorer — Rang AI";
  }

  function firmMatrix(ans) {
    var rows = {}, order = [];
    ans.forEach(function (a) {
      a.firms.forEach(function (f) {
        if (!rows[f.key]) { rows[f.key] = { name: f.name, hits: {} }; order.push(f.key); }
        rows[f.key].hits[a.repeat] = f;
      });
    });
    if (!order.length) return '<p class="empty" style="margin-top:12px">No firms were named in any of the 3 API answers. (The ChatGPT web app named three firms for this question, with a map.)</p>';
    order.sort(function (x, y) { return Object.keys(rows[y].hits).length - Object.keys(rows[x].hits).length || rows[x].name.localeCompare(rows[y].name); });
    var priceCount = 0, total = 0;
    ans.forEach(function (a) { a.firms.forEach(function (f) { total++; if (f.price_reason) priceCount++; }); });
    return '<p class="small muted" style="margin:14px 0 8px">' + order.length + " distinct firms across 3 answers · " + priceCount + " of " + total +
      ' mentions cite a published price. <span style="white-space:nowrap;margin-left:8px"><span class="mark"></span> named</span> <span style="white-space:nowrap;margin-left:10px"><span class="mark p"></span> named for its published price</span></p>' +
      '<div class="table-wrap"><table class="matrix"><thead><tr><th>Firm</th>' + ans.map(function (a) { return "<th>#" + a.repeat + "</th>"; }).join("") + "</tr></thead><tbody>" +
      order.map(function (k) {
        var r = rows[k];
        return "<tr><td>" + esc(r.name) + "</td>" + ans.map(function (a) {
          var f = r.hits[a.repeat];
          return "<td>" + (f ? '<span class="mark' + (f.price_reason ? " p" : "") + '" title="' + (f.price_reason ? "named, cites published price" : "named") + '"></span>' : '<span class="muted">·</span>') + "</td>";
        }).join("") + "</tr>";
      }).join("") + "</tbody></table></div>";
  }
})();
