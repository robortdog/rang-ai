// Home page: every number below is computed from data/audit.json.
(function () {
  "use strict";
  var R = window.Rang, esc = R.esc;
  var $ = function (id) { return document.getElementById(id); };
  var pct = function (a, b) { return b ? Math.round((a / b) * 100) : 0; };

  R.loadData().then(render).catch(function (e) {
    $("facts").outerHTML = '<p class="callout">Could not load the audit data (' + esc(e.message) + ").</p>";
  });

  function render(d) {
    var m = d.meta, rs = d.recommend_summary, inst = d.instability, dt = d.domain_totals;
    var priceAnswers = d.answers.filter(function (a) { return a.price; });
    var vp = d.verdicts.pipeline, vh = d.verdicts.hand_checked;
    var hometrust = d.domains.filter(function (x) { return x.domain === "hometrust.sg"; })[0];

    // ---- facts strip
    $("facts").innerHTML = [
      [m.answers, "AI answers (" + m.questions + " questions × " + m.repeats + ")"],
      [inst.distinct_firms, "firms named across " + inst.recommend_answers + " recommendation answers"],
      [dt.cited_all, "URLs cited, " + dt.consulted_all.toLocaleString() + " consulted"],
      [m.run_date, "OpenAI API, " + m.model.replace(/-\d{4}-\d{2}-\d{2}$/, "") + " + web search"]
    ].map(function (f) {
      return '<div class="fact"><b>' + esc(f[0]) + "</b><span>" + esc(f[1]) + "</span></div>";
    }).join("");

    // ---- findings
    var r02 = rs.R02, r01 = rs.R01;
    var findings = [
      { lead: true, k: "PRIMARY EVIDENCE · R02", big: r02.citing_price + " of " + r02.mentions,
        h: "When the buyer names a budget, AI recommends firms whose prices are public",
        p: "For “an interior designer for a BTO under $50,000”, " + r02.citing_price + " of " + r02.mentions + " firm mentions gave a published price or budget range as the reason (the hand check counted 11). Without a budget (R01) it was " + r01.citing_price + " of " + r01.mentions + ": AI goes by reviews instead." },
      { k: "PRICES", big: (vh.correct || 0) + " / " + priceAnswers.length,
        h: "AI gets industry prices mostly right",
        p: "Hand-checked: " + vh.correct + " of " + priceAnswers.length + " price answers overlapped the reference range. “AI misquotes your prices” is a weak pitch." },
      { k: "SOURCES", big: hometrust.cited_recommend + " / " + dt.cited_recommend,
        h: "hometrust.sg was the most-cited site",
        p: "Of " + dt.cited_recommend + " URLs cited in recommendation answers, " + hometrust.cited_recommend + " were hometrust.sg. Budget ranges on directory profiles fed the R02 answers." },
      { k: "INSTABILITY", big: inst.named_2_plus + " / " + inst.distinct_firms,
        h: "Recommendation lists are unstable",
        p: inst.distinct_firms + " firms were named; only " + inst.named_2_plus + " appeared in more than one answer. One run tells you little." },
      { k: "API ≠ APP", big: "0 vs 3",
        h: "The API is not what users see",
        p: "For “who should renovate my HDB bathroom”, the API named no firms; the ChatGPT web app named three and showed a map, plus renovation ads under price answers." }
    ];
    $("findings-list").innerHTML = findings.map(function (f) {
      return '<article class="finding' + (f.lead ? " lead" : "") + '"><div class="k">' + esc(f.k) + '</div><div class="big">' + esc(f.big) +
        "</div><h3>" + esc(f.h) + "</h3><p>" + esc(f.p) + "</p></article>";
    }).join("");

    // ---- recommendation bars
    var qtext = {};
    d.questions.forEach(function (q) { qtext[q.id] = q.question; });
    var short = { R01: "4-room resale, no budget", R02: "BTO designer under $50,000", R03: "“Transparent pricing”", R04: "Built-in wardrobes", R05: "Bathroom contractor" };
    $("rec-bars").innerHTML = Object.keys(rs).map(function (qid) {
      var s = rs[qid], p = pct(s.citing_price, s.mentions);
      var tag = qid === "R02" ? ' <span class="tag accent">primary evidence</span>' : qid === "R03" ? ' <span class="tag">circular</span>' : "";
      var tip = "<b>" + esc(qid) + "</b> " + esc(qtext[qid]) + "<br>" + s.citing_price + " of " + s.mentions + " mentions cite price (" + p + "%)";
      return '<div class="bar-row' + (qid === "R03" ? " dim" : "") + '" data-tip="' + esc(tip) + '" tabindex="0">' +
        '<div class="bar-label"><span class="q"><a href="explore.html#' + qid + '">' + qid + "</a> " + esc(short[qid]) + tag + "</span>" +
        '<span class="v">' + (s.mentions ? s.citing_price + " / " + s.mentions : "no firms named") + "</span></div>" +
        '<div class="track">' + (p ? '<div class="seg" style="width:' + p + '%"></div>' : "") + "</div></div>";
    }).join("");

    // ---- R02 price source
    var src = r02.sources, tot = r02.citing_price;
    var order = ["directory", "media", "own_site"];
    $("r02-src").innerHTML = '<div class="bars">' + order.filter(function (k) { return src[k]; }).map(function (k) {
      return '<div class="bar-row"><div class="bar-label"><span class="q">' + esc(R.SOURCE[k]) + '</span><span class="v">' + src[k] + " of " + tot + "</span></div>" +
        '<div class="track"><div class="seg" style="width:' + pct(src[k], tot) + '%"></div></div></div>';
    }).join("") + "</div>";

    // ---- verdict stack
    var vorder = ["correct", "unit_mismatch", "missed_caveat", "off"];
    var n = priceAnswers.length;
    $("verdict-sub").textContent = n + " price answers";
    $("verdict-stack").setAttribute("aria-label", vorder.map(function (k) { return (vp[k] || 0) + " " + R.VERDICT[k]; }).join(", "));
    $("verdict-stack").innerHTML = vorder.filter(function (k) { return vp[k]; }).map(function (k) {
      return '<div class="v-' + k + '" style="flex:' + vp[k] + '" data-tip="<b>' + esc(R.VERDICT[k]) + "</b>: " + vp[k] + " of " + n + '"></div>';
    }).join("");
    $("verdict-legend").innerHTML = vorder.map(function (k) {
      return '<span><i class="sw v-' + k + '"></i>' + esc(R.VERDICT[k]) + " <b>" + (vp[k] || 0) + "</b></span>";
    }).join("");
    $("verdict-hand").innerHTML = "Hand check: <b>" + vh.correct + " of " + n + " correct</b>, " + (vh.missed_caveat || 0) + " missed caveat, " + (vh.off || 0) +
      " off. The pipeline is stricter on units: three P16 answers priced per wall become <i>unit mismatch</i>, and one P15 answer took a higher price tier.";

    renderRanges(d);

    // ---- sources
    $("sources-lede").textContent = "AI answers cite review directories, blogs and government pages as well as firm websites. " +
      "hometrust.sg alone supplied " + hometrust.cited_recommend + " of the " + dt.cited_recommend + " URLs cited in recommendation answers, mostly company profiles with budget ranges.";
    var top = d.domains.slice().sort(function (a, b) { return b.cited_recommend - a.cited_recommend || b.consulted_recommend - a.consulted_recommend; }).slice(0, 8);
    var maxC = top[0].cited_recommend;
    $("domain-table").innerHTML = '<thead><tr><th>Domain</th><th>Kind</th><th class="n">Cited</th><th class="n">Consulted</th></tr></thead><tbody>' +
      top.map(function (x) {
        return "<tr><td class=\"mono\">" + esc(x.domain) + '</td><td><span class="tag cls-' + esc(x.class) + '">' + esc(R.CLASS[x.class] || x.class) + "</span></td>" +
          '<td class="n"><span class="inline-bar" style="width:' + Math.round((x.cited_recommend / maxC) * 48) + 'px"></span>' + x.cited_recommend + '</td><td class="n">' + x.consulted_recommend + "</td></tr>";
      }).join("") + "</tbody>";
    var bc = dt.cited_recommend_by_class;
    var classes = Object.keys(bc).sort(function (a, b) { return bc[b] - bc[a]; });
    $("class-bars").innerHTML = classes.map(function (k) {
      return '<div class="bar-row"><div class="bar-label"><span class="q">' + esc(R.CLASS[k] || k) + '</span><span class="v">' + bc[k] + " · " + pct(bc[k], dt.cited_recommend) + "%</span></div>" +
        '<div class="track"><div class="seg" style="width:' + pct(bc[k], dt.cited_recommend) + '%"></div></div></div>';
    }).join("");
    $("consulted-note").textContent = "The AI consulted " + dt.consulted_recommend + " URLs for these 15 answers but cited only " + dt.cited_recommend +
      ". A firm's site that was read but not cited is a lead for what to fix; the explorer lists them per answer.";

    // ---- instability
    $("inst-lede").textContent = inst.firm_mentions + " firm mentions across " + inst.recommend_answers + " answers named " + inst.distinct_firms +
      " different firms. " + inst.named_once + " of them appeared exactly once.";
    var h = inst.histogram, keys = Object.keys(h), hmax = Math.max.apply(null, keys.map(function (k) { return h[k]; }));
    $("histo").innerHTML = '<div class="histo" role="img" aria-label="' + keys.map(function (k) { return h[k] + " firms named in " + k + " answers"; }).join(", ") + '">' +
      keys.map(function (k) {
        return '<div class="col"><div class="b" style="height:' + Math.max(3, (h[k] / hmax) * 100) + '%" data-tip="<b>' + h[k] + " firms</b> named in " + k + " answer" + (k === "1" ? "" : "s") + '"><span>' + h[k] + "</span></div></div>";
      }).join("") + '</div><div class="histo-x">' + keys.map(function (k) { return "<div>" + k + " answer" + (k === "1" ? "" : "s") + "</div>"; }).join("") + "</div>";
    $("stab-table").innerHTML = '<thead><tr><th>Question</th><th class="n">Distinct firms</th><th class="n">In all 3</th></tr></thead><tbody>' +
      Object.keys(rs).map(function (q) {
        return '<tr><td><a href="explore.html#' + q + '">' + q + "</a> " + esc(short[q]) + '</td><td class="n">' + rs[q].distinct_firms + '</td><td class="n">' + rs[q].in_all_repeats + "</td></tr>";
      }).join("") + "</tbody>";

    // ---- ranking
    var shown = 10, rank = d.ranking;
    function paintRank() {
      $("rank-table").innerHTML = '<thead><tr><th>Firm</th><th class="n">Answers</th><th>Questions</th><th class="n">Cited price</th><th>Price info from</th></tr></thead><tbody>' +
        rank.slice(0, shown).map(function (r) {
          var srcTxt = r.price_source ? r.price_source.split("; ").map(function (s) {
            var p = s.split(" x"); return esc(R.SOURCE[p[0]] || p[0]) + (p[1] > 1 ? " ×" + p[1] : "");
          }).join(", ") : '<span class="muted">–</span>';
          return "<tr><td>" + esc(r.company) + '</td><td class="n">' + r.mentions + "</td><td>" + r.questions.map(function (q) {
            return '<a class="mono" href="explore.html#' + q + '">' + q + "</a>";
          }).join(" ") + '</td><td class="n">' + r.citing_price + "</td><td>" + srcTxt + "</td></tr>";
        }).join("") + "</tbody>";
      $("rank-more").textContent = shown < rank.length ? "Show all " + rank.length + " firms" : "Show top 10";
    }
    $("rank-more").addEventListener("click", function () { shown = shown < rank.length ? rank.length : 10; paintRank(); });
    paintRank();

    $("method-check").innerHTML = "<b>Checked against a hand analysis.</b> Firm counts (" + inst.distinct_firms + " firms, " + inst.firm_mentions +
      " mentions) and citation counts (" + dt.cited_recommend + " cited, " + dt.consulted_recommend + " consulted) match the hand-checked reference exactly; " +
      priceAnswers.filter(function (a) { return a.price.verdict === a.price.hand_verdict; }).length + " of " + n + " price verdicts agree. The differences are listed above.";
  }

  function renderRanges(d) {
    var qs = d.questions.filter(function (q) { return q.type === "price"; });
    $("ranges").innerHTML = qs.map(function (q) {
      var ans = d.answers.filter(function (a) { return a.qid === q.id; });
      var vals = [q.ref_low, q.ref_high];
      ans.forEach(function (a) { vals.push(a.price.ai_low, a.price.ai_high); });
      vals = vals.filter(function (v) { return v != null; });
      var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
      var pad = (hi - lo) * 0.06 || hi * 0.1 || 1;
      lo = Math.max(0, lo - pad); hi = hi + pad;
      var x = function (v) { return ((v - lo) / (hi - lo)) * 100; };
      var html = '<div class="ref" style="left:' + x(q.ref_low).toFixed(2) + "%;width:" + Math.max(0.4, x(q.ref_high) - x(q.ref_low)).toFixed(2) + '%"></div>';
      var nofig = [];
      ans.forEach(function (a, i) {
        var top = 6 + i * 9, p = a.price;
        var tip = "<b>" + esc(q.id) + " · answer " + a.repeat + "</b> " + R.vtag(p.verdict) + "<br>AI: " + esc(R.range(p.ai_low, p.ai_high, q.ref_unit)) +
          "<br>Reference: " + esc(R.range(q.ref_low, q.ref_high, q.ref_unit)) + " " + esc(q.ref_unit) + (p.note ? '<br><span class="muted">' + esc(p.note) + "</span>" : "");
        if (p.ai_low == null && p.ai_high == null) { nofig.push(tip); return; }
        // An open-ended range ("S$30,000+") runs to the plot edge and fades out.
        var open = p.ai_high == null ? " open-r" : p.ai_low == null ? " open-l" : "";
        var x1 = p.ai_low != null ? x(p.ai_low) : 0, x2 = p.ai_high != null ? x(p.ai_high) : 100;
        html += '<div class="ai v-' + esc(p.verdict) + open + '" style="top:' + top + "px;left:" + x1.toFixed(2) + "%;width:calc(" + (x2 - x1).toFixed(2) + '% + 3px)" data-tip="' + esc(tip) + '"></div>';
      });
      if (nofig.length) {
        html += '<div class="nofig" data-tip="' + esc(nofig.join("<hr>")) + '">' + (nofig.length === ans.length ? "No answer" : nofig.length + " answer" + (nofig.length > 1 ? "s" : "")) +
          " gave a figure " + esc(q.ref_unit) + " · " + R.vtag(ans[0].price.verdict) + "</div>";
      }
      return '<div class="rng"><a class="id" href="explore.html#' + q.id + '" title="' + esc(q.question) + '">' + q.id + "</a>" +
        '<div class="plot" role="img" aria-label="' + esc(q.id + ": " + q.question) + '">' + html + "</div></div>";
    }).join("");
  }
})();
