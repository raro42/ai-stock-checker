/*! paper desk charts — local D3 v7 (no CDN) */
(function () {
  "use strict";

  var root = document.getElementById("charts-root");
  // Book page uses the same script for since-buy sparklines (no #charts-root).
  if (typeof d3 === "undefined") {
    return;
  }

  var COLORS = [
    "#d4a574",
    "#7dcea0",
    "#6b9acf",
    "#e07a5f",
    "#c4b5a0",
    "#5dade2",
    "#af7ac5",
    "#58d68d",
    "#e2c49a",
    "#9ad0b0",
    "#8fb4d9",
    "#e89a86",
    "#b7aa96",
    "#7ec8e3",
    "#c39bd3",
    "#82e0aa",
    "#c9a36a",
    "#6fbf93",
    "#5b8ab8",
    "#d48972",
    "#d5cbbd",
    "#4aa3c7",
  ];

  function cssVar(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fallback;
  }

  /** Escape free-text before tip.innerHTML (tradermonty #440). */
  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /**
   * FinRobot / Mode A: stamp ?account= onto Charts glance deep-links.
   * Parity with desk_account_href + footer/countdown — bare /desk/* used to
   * bounce a named book to legacy after Charts already kept the query.
   */
  function deskAccountHref(path) {
    var text = String(path == null ? "" : path).trim();
    if (!text || text.indexOf("/desk/static") === 0) {
      return text;
    }
    var params = new URLSearchParams(window.location.search || "");
    var aid = String(params.get("account") || "")
      .trim()
      .toLowerCase();
    if (!aid || !/^[a-z][a-z0-9_-]{0,31}$/.test(aid)) {
      return text;
    }
    var hashIdx = text.indexOf("#");
    var base = hashIdx >= 0 ? text.slice(0, hashIdx) : text;
    var frag = hashIdx >= 0 ? text.slice(hashIdx + 1) : "";
    if (base.indexOf("account=") >= 0) {
      return text;
    }
    var joiner = base.indexOf("?") >= 0 ? "&" : "?";
    var stamped = base + joiner + "account=" + encodeURIComponent(aid);
    return frag ? stamped + "#" + frag : stamped;
  }

  /** Where glance strips append (Charts policy-honesty details). */
  var glanceMount = null;

  function appendGlance(node) {
    (glanceMount || root).appendChild(node);
  }


  function showError(msg) {
    if (!root) return;
    root.innerHTML = "";
    var p = document.createElement("p");
    p.className = "empty";
    p.textContent = msg;
    root.appendChild(p);
  }

  function section(title, id, note) {
    if (!root) return null;
    var wrap = document.createElement("section");
    wrap.className = "block chart-block";
    wrap.setAttribute("aria-labelledby", id);
    var h = document.createElement("h2");
    h.id = id;
    h.textContent = title;
    wrap.appendChild(h);
    if (note) {
      var p = document.createElement("p");
      p.className = "sub";
      p.textContent = note;
      wrap.appendChild(p);
    }
    var mount = document.createElement("div");
    mount.className = "chart-mount";
    wrap.appendChild(mount);
    root.appendChild(wrap);
    return mount;
  }

  function drawEquity(mount, series) {
    if (!series || series.length < 2) {
      // Missing/bool start capital returns [] (refuse invent €0) — same empty
      // as thin fills so Charts never paints a wiped-book path from a stub.
      mount.innerHTML =
        "<p class='empty'>No equity path yet (need readable start capital + fills).</p>";
      return;
    }
    var data = series.map(function (d) {
      return {
        t: new Date(d.t),
        equity: +d.equity,
        label: d.label || "",
        cash: d.cash != null ? +d.cash : null,
        invested: d.invested != null ? +d.invested : null,
      };
    });

    var width = mount.clientWidth || 640;
    var height = 280;
    var margin = { top: 16, right: 16, bottom: 40, left: 56 };

    var tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    tip.setAttribute("role", "status");
    tip.setAttribute("aria-live", "polite");
    mount.appendChild(tip);

    var svg = d3
      .select(mount)
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("role", "img")
      .attr("aria-label", "Paper book equity over time — hover for values");

    var defs = svg.append("defs");
    var grad = defs
      .append("linearGradient")
      .attr("id", "eqFill")
      .attr("x1", "0")
      .attr("x2", "0")
      .attr("y1", "0")
      .attr("y2", "1");
    grad.append("stop").attr("offset", "0%").attr("stop-color", "#d4a574").attr("stop-opacity", 0.35);
    grad.append("stop").attr("offset", "100%").attr("stop-color", "#d4a574").attr("stop-opacity", 0.02);

    var x = d3
      .scaleTime()
      .domain(d3.extent(data, function (d) { return d.t; }))
      .range([margin.left, width - margin.right]);
    var y = d3
      .scaleLinear()
      .domain([
        d3.min(data, function (d) { return d.equity; }) * 0.995,
        d3.max(data, function (d) { return d.equity; }) * 1.005,
      ])
      .nice()
      .range([height - margin.bottom, margin.top]);

    var area = d3
      .area()
      .x(function (d) { return x(d.t); })
      .y0(y.range()[0])
      .y1(function (d) { return y(d.equity); })
      .curve(d3.curveMonotoneX);
    var line = d3
      .line()
      .x(function (d) { return x(d.t); })
      .y(function (d) { return y(d.equity); })
      .curve(d3.curveMonotoneX);

    appendTimeAxis(svg, x, margin, height);
    svg
      .append("g")
      .attr("class", "axis")
      .attr("transform", "translate(" + margin.left + ",0)")
      .call(
        d3
          .axisLeft(y)
          .ticks(5)
          .tickFormat(fmtChartAxisEuro)
          .tickSizeOuter(0)
      );

    svg.append("path").datum(data).attr("fill", "url(#eqFill)").attr("d", area);
    svg
      .append("path")
      .datum(data)
      .attr("fill", "none")
      .attr("stroke", "#d4a574")
      .attr("stroke-width", 2.2)
      .attr("d", line);

    svg
      .selectAll("circle.pt")
      .data(data.slice(1))
      .join("circle")
      .attr("class", "pt")
      .attr("cx", function (d) { return x(d.t); })
      .attr("cy", function (d) { return y(d.equity); })
      .attr("r", 3.5)
      .attr("fill", "#e8efe6")
      .attr("stroke", "#d4a574")
      .attr("stroke-width", 1.5);

    var focus = svg.append("g").style("display", "none");
    focus
      .append("line")
      .attr("class", "focus-x")
      .attr("y1", margin.top)
      .attr("y2", height - margin.bottom)
      .attr("stroke", "rgba(232,239,230,0.35)")
      .attr("stroke-dasharray", "3 3");
    var focusDot = focus
      .append("circle")
      .attr("r", 5)
      .attr("fill", "#e8efe6")
      .attr("stroke", "#d4a574")
      .attr("stroke-width", 1.5);

    var bisect = d3.bisector(function (d) { return d.t; }).left;

    function tipHtml(d) {
      var meta = formatDay(d.t);
      if (d.label) meta += " · " + escapeHtml(d.label);
      var extra = "";
      if (d.cash != null && d.invested != null) {
        extra =
          "<span class='chart-tip-val'>cash " +
          fmtChartUnsignedEuro(d.cash) +
          " · invested " +
          fmtChartUnsignedEuro(d.invested) +
          "</span>";
      }
      return (
        "<strong>€" +
        d3.format(",.2f")(d.equity) +
        "</strong>" +
        "<span class='chart-tip-meta'>" +
        meta +
        "</span>" +
        extra
      );
    }

    function placeTip(d) {
      tip.hidden = false;
      tip.innerHTML = tipHtml(d);
      var mountRect = mount.getBoundingClientRect();
      var svgRect = svg.node().getBoundingClientRect();
      var scaleX = svgRect.width / width;
      var scaleY = svgRect.height / height;
      var left = svgRect.left - mountRect.left + x(d.t) * scaleX + 14;
      var top = svgRect.top - mountRect.top + y(d.equity) * scaleY - 18;
      if (left + tip.offsetWidth > mountRect.width - 8) {
        left = svgRect.left - mountRect.left + x(d.t) * scaleX - tip.offsetWidth - 14;
      }
      tip.style.left = Math.max(4, left) + "px";
      tip.style.top = Math.max(4, top) + "px";
    }

    svg
      .append("rect")
      .attr("class", "equity-hover")
      .attr("x", margin.left)
      .attr("y", margin.top)
      .attr("width", width - margin.left - margin.right)
      .attr("height", height - margin.top - margin.bottom)
      .attr("fill", "transparent")
      .style("cursor", "crosshair")
      .on("mousemove", function (event) {
        var mx = d3.pointer(event, svg.node())[0];
        var t0 = x.invert(mx);
        var i = bisect(data, t0, 1);
        var a = data[i - 1];
        var b = data[i] || a;
        if (!a) return;
        var d = t0 - a.t > b.t - t0 ? b : a;
        focus.style("display", null);
        focus.select(".focus-x").attr("x1", x(d.t)).attr("x2", x(d.t));
        focusDot.attr("cx", x(d.t)).attr("cy", y(d.equity));
        placeTip(d);
      })
      .on("mouseleave", function () {
        focus.style("display", "none");
        tip.hidden = true;
      });

    appendRangeCaption(mount, data[0].t, data[data.length - 1].t);
  }

  function euroLabel(value) {
    // Overview Unrealized hero: ``€+364.38`` / ``€-23.29``. ``+€`` hid that
    // print beside the now tip ``€+364.38``. Refuse null/"" — +null → 0
    // invents calm €+0.00 (cost-shadow).
    if (value == null || value === "") return "n/a";
    var n = +value;
    if (!isFinite(n)) return "n/a";
    return "€" + d3.format("+,.2f")(n);
  }

  /** Unsigned chart euros matching Overview cash: leftover cents stay. */
  function fmtChartUnsignedEuro(value) {
    var n = +value;
    if (!isFinite(n)) return "n/a";
    var valueAbs = Math.abs(n);
    var cents = Math.round(valueAbs * 100) / 100;
    // Sub-cent leftovers keep extra digits so €0.004 cannot look spent.
    if (cents === 0 && valueAbs > 0) {
      var body = valueAbs.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
      return "€" + body;
    }
    if (Math.abs(cents - Math.round(cents)) > 1e-9) {
      return "€" + d3.format(",.2f")(cents);
    }
    return "€" + d3.format(",.0f")(Math.round(cents));
  }

  function fmtChartAxisEuro(value) {
    var n = +value;
    if (!isFinite(n)) return "";
    var unsigned = fmtChartUnsignedEuro(Math.abs(n));
    if (n < 0) return "€-" + unsigned.slice(1);
    return unsigned;
  }

  function coerceEuro(raw) {
    if (raw == null || raw === "") return null;
    var n = +raw;
    return isFinite(n) ? n : null;
  }

  function drawUnrealized(mount, series, nowBit) {
    if (!series || series.length < 2) {
      mount.innerHTML =
        "<p class='empty'>Need a few marks after fills to chart unrealized P&amp;L.</p>";
      return;
    }
    var data = series.map(function (d) {
      // null/undefined must stay null — +null → 0 invents calm +€0.00 / +0.00%.
      var pctRaw = d.unrealized_pct;
      var pct =
        pctRaw == null || pctRaw === ""
          ? null
          : (function () {
              var n = +pctRaw;
              return isFinite(n) ? n : null;
            })();
      return {
        t: new Date(d.t),
        unrealized: coerceEuro(d.unrealized),
        unrealized_pct: pct,
      };
    });
    var marked = data.filter(function (d) {
      return d.unrealized != null;
    });
    if (marked.length < 2) {
      mount.innerHTML =
        "<p class='empty'>Need marked closes after fills to chart unrealized P&amp;L (cost-shadow alone is n/a).</p>";
      return;
    }
    var width = mount.clientWidth || 640;
    var height = 280;
    var margin = { top: 16, right: 16, bottom: 40, left: 64 };

    var tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    tip.setAttribute("role", "status");
    mount.appendChild(tip);

    var nowLabel = nowBit && String(nowBit).trim() ? String(nowBit).trim() : "";
    var svg = d3
      .select(mount)
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("role", "img")
      .attr(
        "aria-label",
        nowLabel
          ? "Unrealized paper P and L over time · now " + nowLabel
          : "Unrealized paper P and L over time"
      );

    var x = d3
      .scaleTime()
      .domain(d3.extent(data, function (d) { return d.t; }))
      .range([margin.left, width - margin.right]);
    var yMin = d3.min(marked, function (d) { return d.unrealized; });
    var yMax = d3.max(marked, function (d) { return d.unrealized; });
    var pad = Math.max(Math.abs(yMax - yMin) * 0.08, 1);
    var y = d3
      .scaleLinear()
      .domain([Math.min(yMin - pad, 0), Math.max(yMax + pad, 0)])
      .nice()
      .range([height - margin.bottom, margin.top]);

    var defs = svg.append("defs");
    var gradUp = defs
      .append("linearGradient")
      .attr("id", "unrealUp")
      .attr("x1", "0").attr("x2", "0").attr("y1", "0").attr("y2", "1");
    gradUp.append("stop").attr("offset", "0%").attr("stop-color", "#7dcea0").attr("stop-opacity", 0.35);
    gradUp.append("stop").attr("offset", "100%").attr("stop-color", "#7dcea0").attr("stop-opacity", 0.02);
    var gradDn = defs
      .append("linearGradient")
      .attr("id", "unrealDn")
      .attr("x1", "0").attr("x2", "0").attr("y1", "0").attr("y2", "1");
    gradDn.append("stop").attr("offset", "0%").attr("stop-color", "#e07a5f").attr("stop-opacity", 0.02);
    gradDn.append("stop").attr("offset", "100%").attr("stop-color", "#e07a5f").attr("stop-opacity", 0.35);

    appendTimeAxis(svg, x, margin, height);
    svg
      .append("g")
      .attr("class", "axis")
      .attr("transform", "translate(" + margin.left + ",0)")
      .call(
        d3
          .axisLeft(y)
          .ticks(5)
          .tickFormat(fmtChartAxisEuro)
          .tickSizeOuter(0)
      );

    svg
      .append("line")
      .attr("x1", margin.left)
      .attr("x2", width - margin.right)
      .attr("y1", y(0))
      .attr("y2", y(0))
      .attr("stroke", "rgba(232,239,230,0.35)")
      .attr("stroke-dasharray", "4 4");

    function hasEuro(d) {
      return d.unrealized != null && isFinite(d.unrealized);
    }
    var area = d3
      .area()
      .defined(hasEuro)
      .x(function (d) { return x(d.t); })
      .y0(y(0))
      .y1(function (d) { return y(d.unrealized); })
      .curve(d3.curveMonotoneX);
    var line = d3
      .line()
      .defined(hasEuro)
      .x(function (d) { return x(d.t); })
      .y(function (d) { return y(d.unrealized); })
      .curve(d3.curveMonotoneX);

    var last = marked[marked.length - 1];
    var stroke = last.unrealized >= 0 ? "#7dcea0" : "#e07a5f";
    var fill = last.unrealized >= 0 ? "url(#unrealUp)" : "url(#unrealDn)";

    svg.append("path").datum(data).attr("fill", fill).attr("d", area);
    svg
      .append("path")
      .datum(data)
      .attr("fill", "none")
      .attr("stroke", stroke)
      .attr("stroke-width", 2.2)
      .attr("d", line);

    var focus = svg.append("g").style("display", "none");
    focus
      .append("line")
      .attr("class", "focus-x")
      .attr("y1", margin.top)
      .attr("y2", height - margin.bottom)
      .attr("stroke", "rgba(232,239,230,0.35)")
      .attr("stroke-dasharray", "3 3");
    var focusDot = focus.append("circle").attr("r", 4.5).attr("fill", stroke);

    var bisect = d3.bisector(function (d) { return d.t; }).left;

    svg
      .append("rect")
      .attr("x", margin.left)
      .attr("y", margin.top)
      .attr("width", width - margin.left - margin.right)
      .attr("height", height - margin.top - margin.bottom)
      .attr("fill", "transparent")
      .style("cursor", "crosshair")
      .on("mousemove", function (event) {
        var mx = d3.pointer(event, svg.node())[0];
        var t0 = x.invert(mx);
        var i = bisect(data, t0, 1);
        var a = data[i - 1];
        var b = data[i] || a;
        if (!a) return;
        var d = t0 - a.t > b.t - t0 ? b : a;
        focus.style("display", null);
        focus.select(".focus-x").attr("x1", x(d.t)).attr("x2", x(d.t));
        tip.hidden = false;
        tip.innerHTML =
          "<strong>" +
          euroLabel(d.unrealized) +
          "</strong>" +
          "<span class='chart-tip-meta'>" +
          formatDay(d.t) +
          "</span>" +
          "<span class='chart-tip-val'>" +
          pctLabel(d.unrealized_pct) +
          " <em>vs cost basis</em></span>";
        var mountRect = mount.getBoundingClientRect();
        var svgRect = svg.node().getBoundingClientRect();
        var scaleX = svgRect.width / width;
        var scaleY = svgRect.height / height;
        var left = svgRect.left - mountRect.left + x(d.t) * scaleX + 14;
        var tipY = hasEuro(d) ? y(d.unrealized) : y(0);
        if (hasEuro(d)) {
          focusDot.style("display", null).attr("cx", x(d.t)).attr("cy", tipY);
        } else {
          focusDot.style("display", "none");
        }
        var top = svgRect.top - mountRect.top + tipY * scaleY - 18;
        if (left + tip.offsetWidth > mountRect.width - 8) {
          left = svgRect.left - mountRect.left + x(d.t) * scaleX - tip.offsetWidth - 14;
        }
        tip.style.left = Math.max(4, left) + "px";
        tip.style.top = Math.max(4, top) + "px";
      })
      .on("mouseleave", function () {
        focus.style("display", "none");
        tip.hidden = true;
      });

    // Allocation pie speaks open € at center; path was hover-only — speak
    // current open €·% under the chart (server bit; never invent in browser).
    if (nowLabel) {
      var nowCap = document.createElement("p");
      nowCap.className = "chart-range";
      nowCap.textContent = "now " + nowLabel;
      mount.appendChild(nowCap);
    }
    appendRangeCaption(mount, data[0].t, data[data.length - 1].t);
  }

  function drawAllocation(mount, rows, openPnlBit) {
    var data = (rows || []).filter(function (d) { return +d.value > 0; });
    if (!data.length) {
      mount.innerHTML = "<p class='empty'>No allocation to chart.</p>";
      return;
    }
    // xang1234 #772 incomplete-denom: null weight_pct = cash unreadable —
    // do not invent a full-book pie from holdings-only €.
    var weightsOk = data.every(function (d) {
      return d.weight_pct != null && d.weight_pct !== "" && isFinite(+d.weight_pct);
    });
    if (!weightsOk) {
      mount.innerHTML =
        "<p class='empty'>Cash unreadable · allocation % n/a.</p>";
      return;
    }
    var width = mount.clientWidth || 640;
    var height = 300;
    var radius = Math.min(width, height) / 2 - 8;
    var svg = d3
      .select(mount)
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("role", "img")
      .attr(
        "aria-label",
        openPnlBit
          ? "Portfolio allocation · open " + openPnlBit
          : "Portfolio allocation"
      );

    var g = svg
      .append("g")
      .attr("transform", "translate(" + width * 0.38 + "," + height / 2 + ")");

    var pie = d3
      .pie()
      .value(function (d) { return d.value; })
      .sort(null);
    var arc = d3.arc().innerRadius(radius * 0.58).outerRadius(radius * 0.92);
    var arcHover = d3.arc().innerRadius(radius * 0.55).outerRadius(radius * 0.96);

    var color = d3
      .scaleOrdinal()
      .domain(data.map(function (d) { return d.symbol; }))
      .range(COLORS);

    var paths = g
      .selectAll("path")
      .data(pie(data))
      .join("path")
      .attr("fill", function (d) { return color(d.data.symbol); })
      .attr("stroke", cssVar("--bg0", "#0c1410"))
      .attr("stroke-width", 2)
      .attr("d", arc)
      .style("cursor", "pointer");

    paths.append("title").text(function (d) {
      var n = d.data.name ? " — " + d.data.name : "";
      var w = allocWeightLabel(d.data);
      var move = allocMoveLabel(d.data);
      var base =
        d.data.symbol +
        n +
        ": €" +
        d3.format(",.2f")(d.data.value) +
        " (" +
        w +
        ")";
      var liveRr = allocLiveRrLabel(d.data);
      // Weight alone hid fat mild open P&L vs tiny deep % (holdings / from-buy peer).
      var sliceLine = move && move !== "n/a" ? base + " · " + move : base;
      return liveRr ? sliceLine + " · " + liveRr : sliceLine;
    });

    paths
      .on("mouseenter", function (_e, d) {
        d3.select(this).transition().duration(160).attr("d", arcHover);
      })
      .on("mouseleave", function () {
        d3.select(this).transition().duration(160).attr("d", arc);
      });

    g.append("text")
      .attr("text-anchor", "middle")
      .attr("dy", "-0.2em")
      .attr("fill", cssVar("--ink", "#e8efe6"))
      .attr("font-family", "Georgia, serif")
      .attr("font-size", 18)
      .text("Book");
    // Slice count alone hid book open P&L (stuck-capital total € peer —
    // per-sleeve €·% still clipped fat mild traps past the legend).
    // Server bit is € · % when cost readable (never invent ±0% in browser).
    var sliceLine = data.length + " slices";
    if (openPnlBit) sliceLine += " · " + openPnlBit;
    g.append("text")
      .attr("text-anchor", "middle")
      .attr("dy", "1.2em")
      .attr("fill", cssVar("--muted", "#9aafa0"))
      .attr("font-size", 12)
      .text(sliceLine);

    var legend = svg
      .append("g")
      .attr("transform", "translate(" + (width * 0.62) + ",24)");
    var items = legend
      .selectAll("g")
      .data(data)
      .join("g")
      .attr("transform", function (_d, i) {
        return "translate(0," + i * 22 + ")";
      });
    items
      .append("rect")
      .attr("width", 10)
      .attr("height", 10)
      .attr("rx", 2)
      .attr("fill", function (d) { return color(d.symbol); });
    items
      .append("text")
      .attr("x", 16)
      .attr("y", 9)
      .attr("fill", cssVar("--ink", "#e8efe6"))
      .attr("font-size", 12)
      .text(function (d) {
        var label = d.name ? d.symbol + " · " + d.name : d.symbol;
        if (label.length > 22) label = label.slice(0, 21) + "…";
        var line = label + "  " + allocWeightLabel(d);
        var move = allocMoveLabel(d);
        var liveRr = allocLiveRrLabel(d);
        // Weight-only legend hid fat mild sleeves vs tiny deep % (portfolio AI
        // count≠€ / holdings + from-buy €·% peer). Cash / cost-shadow stay quiet.
        if (move && move !== "n/a") line += " · " + move;
        if (liveRr) line += " · " + liveRr;
        return line;
      });
  }

  function allocWeightLabel(rowOrValue) {
    // Prefer the server bit so a Charts ``9.22%`` cannot sit beside Book
    // ``9.2% of book``. Refuse null — do not invent calm 0% / "None%".
    if (rowOrValue && typeof rowOrValue === "object") {
      if (rowOrValue.weight_bit != null && rowOrValue.weight_bit !== "") {
        return String(rowOrValue.weight_bit);
      }
      return allocWeightLabel(rowOrValue.weight_pct);
    }
    if (rowOrValue == null || rowOrValue === "") return "n/a";
    var n = +rowOrValue;
    if (!isFinite(n)) return "n/a";
    var mag = Math.abs(n);
    var digits = 1;
    while (digits < 4 && mag !== 0 && Number(mag.toFixed(digits)) === 0) {
      digits += 1;
    }
    return n.toFixed(digits) + "%";
  }

  function allocLiveRrLabel(row) {
    // Book holdings already speak live RR thin/ok/hit. Charts allocation,
    // since-buy, and relative-price legends must not sit a silent € · %
    // or window % beside that sibling print.
    if (row && row.live_rr_bit) return String(row.live_rr_bit);
    return "";
  }

  function allocMoveLabel(row) {
    // Prefer server preformat (holdings_unrealized_move_bit) so bool invent
    // cannot happen in the browser; else coerce € · % like fromBuyMoveLabel.
    if (row && row.unrealized_move != null && row.unrealized_move !== "") {
      return String(row.unrealized_move);
    }
    var eur = coerceEuro(row && row.unrealized);
    if (eur == null) {
      var pctOnly = lotPctLabel(row && row.unrealized_pct);
      return pctOnly === "n/a" ? "n/a" : pctOnly;
    }
    var pct = lotPctLabel(row && row.unrealized_pct);
    if (pct === "n/a") return bookLotEuroLabel(eur);
    return bookLotEuroLabel(eur) + " · " + pct;
  }

  function pctLabel(value) {
    // Refuse null/"" — +null → 0 invents calm +0.00% (cost-shadow).
    if (value == null || value === "") return "n/a";
    var n = +value;
    if (!isFinite(n)) return "n/a";
    return (n >= 0 ? "+" : "") + n.toFixed(2) + "%";
  }

  function lotPctLabel(value) {
    // Book holdings chips keep one decimal (``+3.2%``). Two-decimal
    // pctLabel stamped live ETH ``+3.25%`` beside Book ``+3.2%``. Extra
    // digits stay when one decimal would print ``0.0`` on a nonzero move.
    if (value == null || value === "") return "n/a";
    var n = +value;
    if (!isFinite(n)) return "n/a";
    var mag = Math.abs(n);
    var digits = 1;
    while (digits < 4 && mag !== 0 && Number(mag.toFixed(digits)) === 0) {
      digits += 1;
    }
    return (n >= 0 ? "+" : "") + n.toFixed(digits) + "%";
  }

  function bookLotEuroLabel(value) {
    // Book chips: ``€220.56`` / ``€-222.66``. A plus on the euro hid that print.
    var eur = coerceEuro(value);
    if (eur == null) return "n/a";
    var unsigned = fmtChartUnsignedEuro(Math.abs(eur));
    if (eur < 0) return "€-" + unsigned.slice(1);
    return unsigned;
  }

  function fromBuyMoveLabel(panel) {
    // Prefer the Book chip bit so Charts cannot stamp ``+€220.56 · +3.25%``
    // beside Book ``€220.56 · +3.2%``. Relative-price panels (no unrealized)
    // stay two-decimal window percents so JSON ``2.35`` cannot print ``+2.4%``
    // beside hover ``+2.35%``. Cost-shadow / bool/gap refuse invent via
    // coerceEuro null.
    if (panel && panel.unrealized_move != null && panel.unrealized_move !== "") {
      return String(panel.unrealized_move);
    }
    var eur = coerceEuro(panel && panel.unrealized);
    var hasLotPct =
      panel && panel.unrealized_pct != null && panel.unrealized_pct !== "";
    if (eur == null && !hasLotPct) {
      return pctLabel(panel && panel.change_pct);
    }
    var pctSrc = hasLotPct ? panel.unrealized_pct : panel && panel.change_pct;
    var pct = lotPctLabel(pctSrc);
    if (eur != null) return bookLotEuroLabel(eur) + " · " + pct;
    return pct;
  }

  function formatDay(d) {
    try {
      return d3.utcFormat("%Y-%m-%d")(d);
    } catch (e) {
      return String(d);
    }
  }

  function spanMs(a, b) {
    return Math.abs(+b - +a);
  }

  function timeTickFormat(domain) {
    var ms = spanMs(domain[0], domain[1]);
    var day = 864e5;
    if (ms < 2 * day) return d3.utcFormat("%H:%M");
    if (ms < 100 * day) return d3.utcFormat("%b %d");
    if (ms < 400 * day) return d3.utcFormat("%b %Y");
    return d3.utcFormat("%Y");
  }

  function formatRangeLabel(a, b) {
    if (!a || !b || isNaN(+a) || isNaN(+b)) return "";
    var ms = spanMs(a, b);
    var day = 864e5;
    var fmt =
      ms < 2 * day
        ? d3.utcFormat("%Y-%m-%d %H:%M")
        : d3.utcFormat("%Y-%m-%d");
    return fmt(a) + " → " + fmt(b) + " UTC";
  }

  function appendTimeAxis(svg, x, margin, height) {
    var domain = x.domain();
    svg
      .append("g")
      .attr("class", "axis axis-x")
      .attr("transform", "translate(0," + (height - margin.bottom) + ")")
      .call(
        d3
          .axisBottom(x)
          .ticks(6)
          .tickFormat(timeTickFormat(domain))
          .tickSizeOuter(0)
      );
  }

  function appendRangeCaption(mount, a, b) {
    var label = formatRangeLabel(a, b);
    if (!label) return;
    var cap = document.createElement("p");
    cap.className = "chart-range";
    cap.textContent = label;
    mount.appendChild(cap);
  }

  function appendHtmlLegend(mount, panels, color) {
    var list = document.createElement("ul");
    list.className = "chart-legend";
    list.setAttribute("aria-label", "Series legend — hover to highlight");
    panels.forEach(function (p) {
      var li = document.createElement("li");
      li.className = "chart-legend-item";
      li.dataset.symbol = p.symbol;
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      var moveBit = fromBuyMoveLabel(p);
      var liveRr = allocLiveRrLabel(p);
      var moveSpeak = liveRr ? moveBit + ", " + liveRr : moveBit;
      li.setAttribute(
        "aria-label",
        "Highlight " + p.symbol + ", " + moveSpeak
      );
      var swatch = document.createElement("span");
      swatch.className = "chart-legend-swatch";
      swatch.style.background = color(p.symbol);
      swatch.setAttribute("aria-hidden", "true");
      var label = document.createElement("span");
      label.className = "chart-legend-label";
      var nameBit = p.name && p.name !== p.symbol ? " — " + p.name : "";
      // tradermonty #675: speak aging/stale last daily bar (fresh stays quiet).
      var barBit = "";
      if (p.bar_freshness === "stale" || p.bar_freshness === "aging") {
        barBit = " · bars " + p.bar_freshness;
      }
      label.textContent =
        p.symbol + " " + moveBit + (liveRr ? " · " + liveRr : "") + barBit;
      var barTitle = "";
      if (p.last_bar) {
        barTitle =
          " · last bar " +
          p.last_bar +
          (p.bar_age_label ? " · " + p.bar_age_label : "") +
          (p.bar_freshness ? " · " + p.bar_freshness : "");
      }
      label.title =
        p.symbol +
        nameBit +
        " · " +
        moveBit +
        (liveRr ? " · " + liveRr : "") +
        barTitle;
      if (barBit) {
        li.setAttribute(
          "aria-label",
          "Highlight " +
            p.symbol +
            ", " +
            moveSpeak +
            ", bars " +
            p.bar_freshness
        );
      }
      li.appendChild(swatch);
      li.appendChild(label);
      list.appendChild(li);
    });
    mount.appendChild(list);
    return list;
  }

  function nearestPoint(points, date) {
    if (!points || !points.length) return null;
    var bisect = d3.bisector(function (d) {
      return new Date(d.t);
    }).left;
    var i = bisect(points, date, 1);
    var a = points[i - 1];
    var b = points[i];
    if (!a) return b || null;
    if (!b) return a;
    return date - new Date(a.t) > new Date(b.t) - date ? b : a;
  }

  function drawPrices(mount, panels) {
    if (!panels || !panels.length) {
      mount.innerHTML =
        "<p class='empty'>No price history yet (check network / DESK_CHART_LIVE).</p>";
      return;
    }
    mount.classList.add("chart-mount--interactive");
    var width = mount.clientWidth || 640;
    var height = 300;
    var margin = { top: 12, right: 16, bottom: 40, left: 44 };

    var color = d3
      .scaleOrdinal()
      .domain(panels.map(function (p) {
        return p.symbol;
      }))
      .range(COLORS);

    var bySymbol = {};
    panels.forEach(function (p) {
      bySymbol[p.symbol] = p;
    });

    var legend = appendHtmlLegend(mount, panels, color);

    var tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    tip.setAttribute("role", "status");
    tip.setAttribute("aria-live", "polite");
    mount.appendChild(tip);

    var svg = d3
      .select(mount)
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("role", "img")
      .attr(
        "aria-label",
        "Relative price performance. Hover a legend item or the chart to highlight a series."
      );

    var all = [];
    panels.forEach(function (p) {
      p.points.forEach(function (pt) {
        all.push({ t: new Date(pt.t), rebased: +pt.rebased, symbol: p.symbol });
      });
    });

    var x = d3
      .scaleTime()
      .domain(d3.extent(all, function (d) {
        return d.t;
      }))
      .range([margin.left, width - margin.right]);
    var y = d3
      .scaleLinear()
      .domain(
        d3.extent(all, function (d) {
          return d.rebased;
        })
      )
      .nice()
      .range([height - margin.bottom, margin.top]);

    appendTimeAxis(svg, x, margin, height);
    svg
      .append("g")
      .attr("class", "axis")
      .attr("transform", "translate(" + margin.left + ",0)")
      .call(
        d3
          .axisLeft(y)
          .ticks(5)
          .tickFormat(function (v) {
            return d3.format(".0f")(v);
          })
          .tickSizeOuter(0)
      );

    svg
      .append("line")
      .attr("class", "baseline-100")
      .attr("x1", margin.left)
      .attr("x2", width - margin.right)
      .attr("y1", y(100))
      .attr("y2", y(100))
      .attr("stroke", "rgba(232,239,230,0.2)")
      .attr("stroke-dasharray", "4 4");

    var line = d3
      .line()
      .x(function (d) {
        return x(new Date(d.t));
      })
      .y(function (d) {
        return y(d.rebased);
      })
      .curve(d3.curveMonotoneX);

    var seriesG = svg.append("g").attr("class", "price-series");
    panels.forEach(function (p) {
      seriesG
        .append("path")
        .datum(p.points)
        .attr("class", "price-line")
        .attr("data-symbol", p.symbol)
        .attr("fill", "none")
        .attr("stroke", color(p.symbol))
        .attr("stroke-width", 2)
        .attr("stroke-linejoin", "round")
        .attr("stroke-linecap", "round")
        .attr("d", line);

      var last = p.points[p.points.length - 1];
      if (last) {
        seriesG
          .append("circle")
          .attr("class", "price-end")
          .attr("data-symbol", p.symbol)
          .attr("cx", x(new Date(last.t)))
          .attr("cy", y(last.rebased))
          .attr("r", 3)
          .attr("fill", color(p.symbol));
      }
    });

    var xDomain = x.domain();
    appendRangeCaption(mount, xDomain[0], xDomain[1]);
    var focus = svg.append("g").attr("class", "price-focus").style("display", "none");
    focus
      .append("line")
      .attr("class", "focus-x")
      .attr("y1", margin.top)
      .attr("y2", height - margin.bottom)
      .attr("stroke", "rgba(232,239,230,0.35)")
      .attr("stroke-width", 1)
      .attr("stroke-dasharray", "3 3");
    var focusDot = focus
      .append("circle")
      .attr("r", 5)
      .attr("fill", cssVar("--ink", "#e8efe6"))
      .attr("stroke-width", 2);

    var locked = null; // legend / hit lock
    var reduceMotion =
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function applyHighlight(symbol) {
      seriesG.selectAll(".price-line").each(function () {
        var s = this.getAttribute("data-symbol");
        var on = !symbol || s === symbol;
        d3.select(this)
          .attr("stroke-opacity", on ? 1 : 0.14)
          .attr("stroke-width", symbol && s === symbol ? 3.2 : 2);
        if (symbol && s === symbol) {
          this.parentNode.appendChild(this);
        }
      });
      seriesG.selectAll(".price-end").each(function () {
        var s = this.getAttribute("data-symbol");
        var on = !symbol || s === symbol;
        d3.select(this)
          .attr("fill-opacity", on ? 1 : 0.14)
          .attr("r", symbol && s === symbol ? 4.5 : 3);
        if (symbol && s === symbol) {
          this.parentNode.appendChild(this);
        }
      });
      Array.prototype.forEach.call(legend.querySelectorAll(".chart-legend-item"), function (li) {
        var on = !symbol || li.dataset.symbol === symbol;
        li.classList.toggle("is-active", !!symbol && li.dataset.symbol === symbol);
        li.classList.toggle("is-dimmed", !!symbol && !on);
      });
    }

    function hideFocus() {
      focus.style("display", "none");
      tip.hidden = true;
    }

    function showFocus(panel, pt) {
      if (!panel || !pt) {
        hideFocus();
        return;
      }
      var tx = x(new Date(pt.t));
      var ty = y(pt.rebased);
      focus.style("display", null);
      focus.select(".focus-x").attr("x1", tx).attr("x2", tx);
      focusDot
        .attr("cx", tx)
        .attr("cy", ty)
        .attr("stroke", color(panel.symbol));

      var fromPar = pt.rebased - 100;
      var liveRr = allocLiveRrLabel(panel);
      tip.hidden = false;
      tip.innerHTML =
        "<strong>" +
        escapeHtml(panel.symbol) +
        "</strong>" +
        (panel.name && panel.name !== panel.symbol
          ? "<span class='chart-tip-name'>" +
            escapeHtml(panel.name) +
            "</span>"
          : "") +
        "<span class='chart-tip-meta'>" +
        formatDay(new Date(pt.t)) +
        "</span>" +
        "<span class='chart-tip-val'>" +
        (+pt.rebased).toFixed(2) +
        " <em>(" +
        pctLabel(fromPar) +
        " vs start)" +
        (liveRr ? " · " + escapeHtml(liveRr) : "") +
        "</em></span>";

      var svgNode = svg.node();
      var mountRect = mount.getBoundingClientRect();
      var svgRect = svgNode.getBoundingClientRect();
      var scaleX = svgRect.width / width;
      var scaleY = svgRect.height / height;
      var left = svgRect.left - mountRect.left + tx * scaleX + 14;
      var top = svgRect.top - mountRect.top + ty * scaleY - 18;
      if (left + tip.offsetWidth > mountRect.width - 8) {
        left = svgRect.left - mountRect.left + tx * scaleX - tip.offsetWidth - 14;
      }
      if (top < 4) top = 4;
      tip.style.left = Math.max(4, left) + "px";
      tip.style.top = top + "px";
    }

    function pickSeriesAt(mx, my, preferSymbol) {
      var date = x.invert(mx);
      var candidates = [];
      panels.forEach(function (p) {
        if (preferSymbol && p.symbol !== preferSymbol) return;
        var pt = nearestPoint(p.points, date);
        if (!pt) return;
        var py = y(pt.rebased);
        candidates.push({
          panel: p,
          pt: pt,
          dist: Math.abs(py - my),
        });
      });
      if (!candidates.length && preferSymbol) {
        return pickSeriesAt(mx, my, null);
      }
      candidates.sort(function (a, b) {
        return a.dist - b.dist;
      });
      return candidates[0] || null;
    }

    function onPointer(mx, my) {
      if (
        mx < margin.left ||
        mx > width - margin.right ||
        my < margin.top ||
        my > height - margin.bottom
      ) {
        if (!locked) {
          applyHighlight(null);
          hideFocus();
        }
        return;
      }
      var hit = pickSeriesAt(mx, my, locked);
      if (!hit) return;
      applyHighlight(hit.panel.symbol);
      showFocus(hit.panel, hit.pt);
    }

    function pointerFromEvent(event) {
      var pt = d3.pointer(event, svg.node());
      return { mx: pt[0], my: pt[1] };
    }

    svg
      .append("rect")
      .attr("class", "price-overlay")
      .attr("x", margin.left)
      .attr("y", margin.top)
      .attr("width", width - margin.left - margin.right)
      .attr("height", height - margin.top - margin.bottom)
      .attr("fill", "transparent")
      .style("cursor", "crosshair")
      .on("mousemove", function (event) {
        var p = pointerFromEvent(event);
        onPointer(p.mx, p.my);
      })
      .on("mouseleave", function () {
        if (locked) {
          applyHighlight(locked);
          hideFocus();
        } else {
          applyHighlight(null);
          hideFocus();
        }
      });

    // Wide invisible strokes for direct line hover (under overlay? overlay captures all —
    // so legend + nearest-y on overlay is enough. Also wire legend.)

    function lockSymbol(symbol) {
      locked = symbol;
      applyHighlight(symbol);
      var panel = bySymbol[symbol];
      if (panel && panel.points.length) {
        showFocus(panel, panel.points[panel.points.length - 1]);
      }
    }

    function unlockSymbol() {
      locked = null;
      applyHighlight(null);
      hideFocus();
    }

    Array.prototype.forEach.call(legend.querySelectorAll(".chart-legend-item"), function (li) {
      li.addEventListener("mouseenter", function () {
        lockSymbol(li.dataset.symbol);
      });
      li.addEventListener("mouseleave", function () {
        unlockSymbol();
      });
      li.addEventListener("focus", function () {
        lockSymbol(li.dataset.symbol);
      });
      li.addEventListener("blur", function () {
        unlockSymbol();
      });
      li.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          if (locked === li.dataset.symbol) unlockSymbol();
          else lockSymbol(li.dataset.symbol);
        }
      });
    });

    if (!reduceMotion) {
      seriesG.selectAll(".price-line").classed("price-line--animated", true);
    }
  }

  function drawSparks(panels) {
    var by = {};
    (panels || []).forEach(function (p) {
      by[p.symbol] = p;
    });
    Array.prototype.forEach.call(
      document.querySelectorAll(".hold-spark[data-symbol]"),
      function (el) {
        var panel = by[el.dataset.symbol];
        el.innerHTML = "";
        if (!panel || !panel.points || panel.points.length < 2) {
          el.classList.add("is-empty");
          el.title = "No since-buy path yet";
          return;
        }
        el.classList.remove("is-empty");
        var data = panel.points.map(function (pt) {
          return {
            t: new Date(pt.t),
            close: +pt.close,
            rebased: +pt.rebased,
          };
        });
        var t0 = data[0].t;
        var t1 = data[data.length - 1].t;
        var range = formatRangeLabel(t0, t1);
        var spanH = +panel.span_hours;
        if (!isFinite(spanH)) spanH = spanMs(t0, t1) / 36e5;
        var spanTxt =
          spanH < 48
            ? spanH.toFixed(1) + "h hold"
            : (spanH / 24).toFixed(1) + "d hold";
        var tipLine =
          panel.symbol +
          " · " +
          range +
          " · " +
          fromBuyMoveLabel(panel) +
          (allocLiveRrLabel(panel) ? " · " + allocLiveRrLabel(panel) : "") +
          " vs avg cost (100)";
        el.title = tipLine;
        el.setAttribute(
          "aria-label",
          tipLine + ". Path rebased to average buy; no forecast."
        );

        var chart = document.createElement("div");
        chart.className = "hold-spark-chart";
        el.appendChild(chart);

        var width = Math.max(chart.clientWidth || el.clientWidth || 280, 160);
        var height = 72;
        var pad = { top: 10, right: 44, bottom: 22, left: 8 };
        var innerW = width - pad.left - pad.right;
        var innerH = height - pad.top - pad.bottom;

        var x = d3
          .scaleUtc()
          .domain(d3.extent(data, function (d) {
            return d.t;
          }))
          .range([0, innerW]);
        var yDomain = d3.extent(data, function (d) {
          return d.rebased;
        });
        // Keep avg-cost (100) in view so the dashed baseline means something.
        yDomain = [Math.min(yDomain[0], 99.5), Math.max(yDomain[1], 100.5)];
        var y = d3.scaleLinear().domain(yDomain).nice().range([innerH, 0]);
        // Cost-shadow-only panels speak change_pct null → muted, not up tint
        // (null >= 0 is false and would paint down as if underwater).
        var ink = cssVar("--muted", "#8a9688");
        var stroke = ink;
        if (panel.change_pct != null && isFinite(+panel.change_pct)) {
          stroke =
            +panel.change_pct >= 0
              ? cssVar("--up", "#7dcea0")
              : cssVar("--down", "#e07a5f");
        }

        var svg = d3
          .select(chart)
          .append("svg")
          .attr("viewBox", "0 0 " + width + " " + height)
          .attr("aria-hidden", "true");
        var g = svg
          .append("g")
          .attr("transform", "translate(" + pad.left + "," + pad.top + ")");

        // Avg-cost baseline (=100)
        if (y.domain()[0] <= 100 && y.domain()[1] >= 100) {
          g.append("line")
            .attr("x1", 0)
            .attr("x2", innerW)
            .attr("y1", y(100))
            .attr("y2", y(100))
            .attr("stroke", "rgba(232,239,230,0.28)")
            .attr("stroke-dasharray", "3 3");
          g.append("text")
            .attr("x", 0)
            .attr("y", y(100) - 3)
            .attr("fill", ink)
            .attr("font-size", 9)
            .attr("font-family", "ui-monospace, SFMono-Regular, Menlo, monospace")
            .text("avg buy");
        }

        var line = d3
          .line()
          .x(function (d) {
            return x(d.t);
          })
          .y(function (d) {
            return y(d.rebased);
          })
          .curve(d3.curveMonotoneX);
        g.append("path")
          .datum(data)
          .attr("fill", "none")
          .attr("stroke", stroke)
          .attr("stroke-width", 1.7)
          .attr("d", line);

        // Buy marker
        g.append("circle")
          .attr("cx", x(t0))
          .attr("cy", y(data[0].rebased))
          .attr("r", 2.5)
          .attr("fill", ink);
        g.append("text")
          .attr("x", x(t0) + 4)
          .attr("y", y(data[0].rebased) - 4)
          .attr("fill", ink)
          .attr("font-size", 9)
          .attr("font-family", "ui-monospace, SFMono-Regular, Menlo, monospace")
          .text("buy");

        // End %
        g.append("text")
          .attr("x", innerW + 4)
          .attr("y", y(data[data.length - 1].rebased) + 3)
          .attr("fill", stroke)
          .attr("font-size", 10)
          .attr("font-family", "ui-monospace, SFMono-Regular, Menlo, monospace")
          .text(
            lotPctLabel(
              panel.unrealized_pct != null
                ? panel.unrealized_pct
                : panel.change_pct
            )
          );

        // Time axis: start / end
        var tickFmt = timeTickFormat([t0, t1]);
        g.append("text")
          .attr("x", 0)
          .attr("y", innerH + 14)
          .attr("fill", ink)
          .attr("font-size", 9)
          .attr("font-family", "ui-monospace, SFMono-Regular, Menlo, monospace")
          .text(tickFmt(t0));
        g.append("text")
          .attr("x", innerW)
          .attr("y", innerH + 14)
          .attr("text-anchor", "end")
          .attr("fill", ink)
          .attr("font-size", 9)
          .attr("font-family", "ui-monospace, SFMono-Regular, Menlo, monospace")
          .text(tickFmt(t1));

        var tip = document.createElement("div");
        tip.className = "hold-spark-tip";
        tip.hidden = true;
        el.appendChild(tip);

        var overlay = g
          .append("rect")
          .attr("width", innerW)
          .attr("height", innerH)
          .attr("fill", "transparent")
          .style("cursor", "crosshair");
        var cross = g
          .append("line")
          .attr("y1", 0)
          .attr("y2", innerH)
          .attr("stroke", "rgba(232,239,230,0.35)")
          .attr("stroke-width", 1)
          .style("display", "none");
        var focus = g
          .append("circle")
          .attr("r", 3)
          .attr("fill", stroke)
          .style("display", "none");

        overlay.on("mousemove", function (event) {
          var xm = d3.pointer(event, this)[0];
          var ht = x.invert(xm);
          var i = d3.bisector(function (d) {
            return d.t;
          }).center(data, ht);
          var d = data[Math.max(0, Math.min(data.length - 1, i))];
          cross
            .attr("x1", x(d.t))
            .attr("x2", x(d.t))
            .style("display", null);
          focus.attr("cx", x(d.t)).attr("cy", y(d.rebased)).style("display", null);
          tip.hidden = false;
          // Cost-shadow panels: change_pct null → tip speaks n/a, never
          // invent +0.00% from rebased=100 stubs (xang1234 refuse-shadow).
          var tipPct =
            panel.change_pct == null ? null : d.rebased - 100;
          var tipMoney =
            panel.change_pct == null
              ? "cost €" +
                d.close.toLocaleString(undefined, {
                  maximumFractionDigits: 2,
                })
              : "€" +
                d.close.toLocaleString(undefined, {
                  maximumFractionDigits: 2,
                });
          tip.textContent =
            formatDay(d.t) +
            (spanH < 48 ? " " + d3.utcFormat("%H:%M")(d.t) + " UTC" : "") +
            " · " +
            tipMoney +
            " · " +
            lotPctLabel(tipPct) +
            " vs buy";
        });
        overlay.on("mouseleave", function () {
          cross.style("display", "none");
          focus.style("display", "none");
          tip.hidden = true;
        });

        var cap = document.createElement("p");
        cap.className = "hold-spark-cap";
        var nPts = data.length;
        var grain =
          spanH < 36
            ? "buy → current mark (intraday; daily bars not useful yet)"
            : nPts + " marks since buy";
        cap.textContent =
          range + " · " + spanTxt + " · " + grain + " · dashed = avg cost (100)";
        el.appendChild(cap);
      }
    );
  }

  function renderLiveRrGlance(payload) {
    // Charts JSON already speaks snapshot live_rr. The Charts page cannot
    // stay silent beside /desk/api/charts live RR thin. Unmarked stays quiet.
    var el = document.getElementById("charts-live-rr");
    if (!el) return;
    var line =
      payload &&
      payload.live_rr_ready &&
      typeof payload.live_rr === "string"
        ? payload.live_rr.trim()
        : "";
    if (!line) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.textContent = "Live RR · " + line;
  }

  function renderScanCoverage(payload) {
    // Charts HTML already speaks scan coverage on first paint.
    // A later D3 fetch cannot stamp a second strip beside that snapshot.
    if (document.querySelector("p.scan-coverage")) return;
    var lineText =
      payload && typeof payload.scan_report_coverage === "string"
        ? payload.scan_report_coverage
        : "";
    if (!lineText) {
      var cov =
        payload && typeof payload.scan_coverage_line === "string"
          ? payload.scan_coverage_line
          : "";
      var cyc =
        payload && typeof payload.scan_cycle_line === "string"
          ? payload.scan_cycle_line
          : "";
      lineText = cov;
      if (
        cyc &&
        cyc !== "universe missing" &&
        cyc !== "universe unreadable" &&
        lineText.indexOf(cyc) === -1
      ) {
        lineText = lineText ? lineText + " · " + cyc : cyc;
      }
    }
    if (!lineText) return;
    var p = document.createElement("p");
    p.className = "sub scan-coverage";
    p.textContent = lineText;
    root.appendChild(p);
  }

  function renderScanFreshness(payload) {
    // Charts HTML already speaks scan freshness on first paint.
    // A later D3 fetch cannot stamp a second strip beside that snapshot.
    if (document.querySelector("p.scan-fresh")) return;
    var fresh = payload && payload.scan_freshness;
    if (!fresh || !fresh.ready) return;
    var ageLabel = typeof fresh.age_label === "string" ? fresh.age_label : "";
    var lineText = typeof fresh.line === "string" ? fresh.line : "";
    var pinCore = "";
    if (
      typeof fresh.archive_pin_bit_core === "string" &&
      fresh.archive_pin_bit_core
    ) {
      pinCore = fresh.archive_pin_bit_core;
    } else if (
      typeof fresh.archive_pin_bit === "string" &&
      fresh.archive_pin_bit
    ) {
      pinCore = fresh.archive_pin_bit;
    }
    var p = document.createElement("p");
    p.className = "scan-fresh " + (fresh.tone || "unknown");
    if (typeof fresh.scan_time === "string" && fresh.scan_time) {
      p.title = fresh.scan_time;
    }
    var tone = document.createElement("span");
    tone.className = "scan-fresh-tone";
    tone.textContent = String(fresh.tone || "unknown");
    p.appendChild(tone);
    // xang1234 snapshot-first: aging/stale paint is last-publish, not a live scan.
    if (typeof fresh.snapshot_bit === "string" && fresh.snapshot_bit) {
      var sepS = document.createElement("span");
      sepS.className = "pretrade-sep";
      sepS.setAttribute("aria-hidden", "true");
      sepS.textContent = "·";
      p.appendChild(sepS);
      var snap = document.createElement("span");
      snap.className =
        "scan-fresh-snapshot" + (fresh.snapshot === true ? " warn" : "");
      snap.textContent = fresh.snapshot_bit;
      p.appendChild(snap);
    }
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    p.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "scan-fresh-body";
    body.textContent = ageLabel || lineText;
    p.appendChild(body);
    // age_label owns the body — pin core would otherwise stay inside the clipped line.
    if (pinCore && ageLabel) {
      var sepPin = document.createElement("span");
      sepPin.className = "pretrade-sep";
      sepPin.setAttribute("aria-hidden", "true");
      sepPin.textContent = "·";
      p.appendChild(sepPin);
      var pin = document.createElement("span");
      pin.className =
        "scan-fresh-pin" + (fresh.archive_pin_warn === true ? " warn" : "");
      pin.textContent = pinCore;
      p.appendChild(pin);
    }
    if (typeof fresh.provenance_bit === "string" && fresh.provenance_bit) {
      var sepP = document.createElement("span");
      sepP.className = "pretrade-sep";
      sepP.setAttribute("aria-hidden", "true");
      sepP.textContent = "·";
      p.appendChild(sepP);
      var prov = document.createElement("span");
      prov.className =
        "scan-fresh-prov" + (fresh.provenance !== "live" ? " warn" : "");
      prov.textContent = fresh.provenance_bit;
      p.appendChild(prov);
    }
    if (
      typeof fresh.scan_vs_cash_clash === "string" &&
      fresh.scan_vs_cash_clash
    ) {
      var sepC = document.createElement("span");
      sepC.className = "pretrade-sep";
      sepC.setAttribute("aria-hidden", "true");
      sepC.textContent = "·";
      p.appendChild(sepC);
      var clash = document.createElement("span");
      clash.className = "scan-fresh-clash warn";
      clash.textContent = fresh.scan_vs_cash_clash;
      p.appendChild(clash);
    }
    if (
      typeof fresh.scan_time === "string" &&
      fresh.scan_time &&
      ageLabel
    ) {
      var sep2 = document.createElement("span");
      sep2.className = "pretrade-sep";
      sep2.setAttribute("aria-hidden", "true");
      sep2.textContent = "·";
      p.appendChild(sep2);
      var when = document.createElement("span");
      when.className = "scan-fresh-when";
      when.textContent = fresh.scan_time;
      p.appendChild(when);
    }
    appendGlance(p);
    if (
      typeof fresh.archive_pin_lean === "string" &&
      fresh.archive_pin_lean
    ) {
      var leanWarn = fresh.archive_pin_lean_warn === true;
      var details = document.createElement("details");
      details.className = "scan-fresh-pin-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("pin lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof fresh.archive_pin_lean_meta === "string" &&
        fresh.archive_pin_lean_meta
          ? fresh.archive_pin_lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "scan-fresh-pin-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = fresh.archive_pin_lean;
      details.appendChild(leanBody);
      appendGlance(details);
    }
  }

  function renderBreadthGlance(payload) {
    // Charts HTML already speaks scan breadth on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.breadth-glance")) return;
    var glance = payload && payload.breadth_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "breadth-glance";
    wrap.setAttribute("aria-labelledby", "charts-breadth-h");
    var h = document.createElement("h2");
    h.id = "charts-breadth-h";
    h.className = "visually-hidden";
    h.textContent = "Scan breadth beside charts";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "breadth-glance-line";
    var tone = document.createElement("span");
    tone.className = "breadth-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Breadth";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "breadth-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "breadth-glance-link";
    link.href = deskAccountHref("/desk/breadth");
    link.textContent = "Full breadth →";
    line.appendChild(link);
    wrap.appendChild(line);
    // Breadth tape already folds max/avg/σ. The clipped line must not hide it.
    var chopLine =
      typeof glance.chop_line === "string" ? glance.chop_line : "";
    if (glance.chop_ready === true && chopLine) {
      var chopWarn = glance.chop_warn === true;
      var chopMeta =
        typeof glance.chop_meta === "string" && glance.chop_meta
          ? glance.chop_meta
          : "quiet";
      var chop = document.createElement("details");
      chop.className = "chop-honesty" + (chopWarn ? " warn" : "");
      if (chopWarn) chop.open = true;
      var chopSummary = document.createElement("summary");
      chopSummary.appendChild(document.createTextNode("Flip-run chop "));
      var chopMetaEl = document.createElement("span");
      chopMetaEl.className = "meta";
      chopMetaEl.textContent = chopMeta;
      chopSummary.appendChild(chopMetaEl);
      chop.appendChild(chopSummary);
      var chopNote = document.createElement("p");
      chopNote.className = "sub";
      chopNote.textContent =
        "StockBee storm-size distribution — scan-list only; display only; not a gate.";
      chop.appendChild(chopNote);
      var chopWeight = document.createElement("p");
      chopWeight.className = "weight" + (chopWarn ? " warn" : "");
      chopWeight.textContent = chopLine;
      chop.appendChild(chopWeight);
      wrap.appendChild(chop);
    }
    // Tape summary already folds history gaps. The clipped line must not hide them.
    var gapLine =
      typeof glance.gap_line === "string" ? glance.gap_line : "";
    if (glance.gap_ready === true && gapLine) {
      var gapWarn = glance.gap_warn === true;
      var gapMeta =
        typeof glance.gap_meta === "string" && glance.gap_meta
          ? glance.gap_meta
          : "quiet";
      var gap = document.createElement("details");
      gap.className = "gap-honesty" + (gapWarn ? " warn" : "");
      if (gapWarn) gap.open = true;
      var gapSummary = document.createElement("summary");
      gapSummary.appendChild(document.createTextNode("History gaps "));
      var gapMetaEl = document.createElement("span");
      gapMetaEl.className = "meta";
      gapMetaEl.textContent = gapMeta;
      gapSummary.appendChild(gapMetaEl);
      gap.appendChild(gapSummary);
      var gapNote = document.createElement("p");
      gapNote.className = "sub";
      gapNote.textContent =
        "Weekday sessions missing between stored scan days — not a no-change day. Display only; not a gate.";
      gap.appendChild(gapNote);
      var gapWeight = document.createElement("p");
      gapWeight.className = "weight" + (gapWarn ? " warn" : "");
      gapWeight.textContent = gapLine;
      gap.appendChild(gapWeight);
      wrap.appendChild(gap);
    }
    // Recent days already name a failed replay. The clipped line must not hide it.
    var replayLine =
      typeof glance.replay_line === "string" ? glance.replay_line : "";
    if (glance.replay_ready === true && replayLine) {
      var replayWarn = glance.replay_warn === true;
      var replayMeta =
        typeof glance.replay_meta === "string" && glance.replay_meta
          ? glance.replay_meta
          : "quiet";
      var replay = document.createElement("details");
      replay.className = "replay-honesty" + (replayWarn ? " warn" : "");
      if (replayWarn) replay.open = true;
      var replaySummary = document.createElement("summary");
      replaySummary.appendChild(document.createTextNode("Replay skip "));
      var replayMetaEl = document.createElement("span");
      replayMetaEl.className = "meta";
      replayMetaEl.textContent = replayMeta;
      replaySummary.appendChild(replayMetaEl);
      replay.appendChild(replaySummary);
      var replayNote = document.createElement("p");
      replayNote.className = "sub";
      replayNote.textContent =
        "Same-day failed scan replay left out of the kept log. The count names empty, damaged, blank, or unkeyed. Display only; not a gate.";
      replay.appendChild(replayNote);
      var replayWeight = document.createElement("p");
      replayWeight.className = "weight" + (replayWarn ? " warn" : "");
      replayWeight.textContent = replayLine;
      replay.appendChild(replayWeight);
      wrap.appendChild(replay);
    }
    // Recent days already name a later good publish. The clipped line must not hide it.
    var newestLine =
      typeof glance.newest_line === "string" ? glance.newest_line : "";
    if (glance.newest_ready === true && newestLine) {
      var newestWarn = glance.newest_warn === true;
      var newestMeta =
        typeof glance.newest_meta === "string" && glance.newest_meta
          ? glance.newest_meta
          : "quiet";
      var newest = document.createElement("details");
      newest.className = "newest-honesty" + (newestWarn ? " warn" : "");
      if (newestWarn) newest.open = true;
      var newestSummary = document.createElement("summary");
      newestSummary.appendChild(document.createTextNode("Newest contentful "));
      var newestMetaEl = document.createElement("span");
      newestMetaEl.className = "meta";
      newestMetaEl.textContent = newestMeta;
      newestSummary.appendChild(newestMetaEl);
      newest.appendChild(newestSummary);
      var newestNote = document.createElement("p");
      newestNote.className = "sub";
      newestNote.textContent =
        "The open scan is the later of several good same-day publishes. prior and open are filename clocks (UTC). +gap is the last step from the previous good report, not age-since-now and not file mtime. When three or more are good, first is the day's earliest clock and since first is the span from that publish. When four or more are good, N between first and prior counts the good publishes those three clocks do not name, and mid / mids name when those middles sat (one clock, or earliest…latest). An unreadable first/prior/open stamp speaks stamp missing. End-stamp missing share sits under end stamps. Display only; not a gate.";
      newest.appendChild(newestNote);
      var newestWeight = document.createElement("p");
      newestWeight.className = "weight" + (newestWarn ? " warn" : "");
      newestWeight.textContent = newestLine;
      newest.appendChild(newestWeight);
      wrap.appendChild(newest);
    }
    // Mid-stamp thin/share must not bury clocks on the newest strip.
    var midLine =
      typeof glance.mid_stamps_line === "string" ? glance.mid_stamps_line : "";
    if (glance.mid_stamps_ready === true && midLine) {
      var midWarn = glance.mid_stamps_warn === true;
      var midMeta =
        typeof glance.mid_stamps_meta === "string" && glance.mid_stamps_meta
          ? glance.mid_stamps_meta
          : "thin";
      var mid = document.createElement("details");
      mid.className = "mid-stamps-honesty" + (midWarn ? " warn" : "");
      if (midWarn) mid.open = true;
      var midSummary = document.createElement("summary");
      midSummary.appendChild(document.createTextNode("Mid stamps "));
      var midMetaEl = document.createElement("span");
      midMetaEl.className = "meta";
      midMetaEl.textContent = midMeta;
      midSummary.appendChild(midMetaEl);
      mid.appendChild(midSummary);
      var midNote = document.createElement("p");
      midNote.className = "sub";
      midNote.textContent =
        "Readable mid filename clocks are fewer than the between count — absolute thin ≠ missing share, and lean ≠ ±pp. Display only; not a gate.";
      mid.appendChild(midNote);
      var midWeight = document.createElement("p");
      midWeight.className = "weight" + (midWarn ? " warn" : "");
      midWeight.textContent = midLine;
      mid.appendChild(midWeight);
      wrap.appendChild(mid);
    }
    // End-stamp share/lean/Δ must not bury clocks on the newest strip.
    var endLine =
      typeof glance.end_stamps_line === "string" ? glance.end_stamps_line : "";
    if (glance.end_stamps_ready === true && endLine) {
      var endWarn = glance.end_stamps_warn === true;
      var endMeta =
        typeof glance.end_stamps_meta === "string" && glance.end_stamps_meta
          ? glance.end_stamps_meta
          : "thin";
      var end = document.createElement("details");
      end.className = "end-stamps-honesty" + (endWarn ? " warn" : "");
      if (endWarn) end.open = true;
      var endSummary = document.createElement("summary");
      endSummary.appendChild(document.createTextNode("End stamps "));
      var endMetaEl = document.createElement("span");
      endMetaEl.className = "meta";
      endMetaEl.textContent = endMeta;
      endSummary.appendChild(endMetaEl);
      end.appendChild(endSummary);
      var endNote = document.createElement("p");
      endNote.className = "sub";
      endNote.textContent =
        "Unstamped first/prior/open ownership — absolute missing ≠ share, and lean ≠ ±pp. Role stamp missing stays under newest. Display only; not a gate.";
      end.appendChild(endNote);
      var endWeight = document.createElement("p");
      endWeight.className = "weight" + (endWarn ? " warn" : "");
      endWeight.textContent = endLine;
      end.appendChild(endWeight);
      wrap.appendChild(end);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Scan-list estimate A/D + near-high (priced counts) — not full-universe. Flip-run max/avg/σ sits under chop. History gaps sit under gaps. Replay skip sits under replay. Newest of several good scans sits under newest. Mid-stamp thin sits under mid stamps. End-stamp missing share sits under end stamps. Display only, not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderScreenerCountsGlance(payload) {
    // Charts HTML already speaks Screener list counts on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.screener-counts-glance")) return;
    var counts = payload && payload.screener_counts;
    if (!counts) return;
    // Bool lean must not become the word "true" (desk fold peer).
    var core = typeof counts.weight_core === "string" ? counts.weight_core : "";
    var lean = typeof counts.weight_lean === "string" ? counts.weight_lean : "";
    // Missing artifact stays the silent "row slots" chip — same as Screener.
    if ((!core || core === "row slots") && !lean) return;
    var wrap = document.createElement("section");
    wrap.className = "screener-counts-glance";
    wrap.setAttribute("aria-labelledby", "charts-screener-counts-h");
    var h = document.createElement("h2");
    h.id = "charts-screener-counts-h";
    h.className = "visually-hidden";
    h.textContent = "Screener list counts beside charts";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "screener-counts-glance-line";
    var tone = document.createElement("span");
    var warn = counts.tone === "warn";
    tone.className = "screener-counts-glance-tone" + (warn ? " warn" : "");
    tone.textContent = "Total";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "screener-counts-glance-body" + (warn ? " warn" : "");
    body.textContent = core || "row slots";
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "screener-counts-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (lean) {
      var details = document.createElement("details");
      details.className = "screener-weight-lean" + (warn ? " warn" : "");
      if (warn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("weight lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof counts.weight_lean_meta === "string" && counts.weight_lean_meta
          ? counts.weight_lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className = "screener-weight-lean-body" + (warn ? " warn" : "");
      leanBody.textContent = lean;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Screener Total beside charts — unique/dup and junk shares. Clipped lean sits under weight lean. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPretradeGlance(payload) {
    // Charts HTML already speaks Pre-trade on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.pretrade-glance")) return;
    var glance = payload && payload.pretrade_glance;
    if (!glance || !glance.ready || !glance.level) return;
    var wrap = document.createElement("section");
    wrap.className = "pretrade-glance";
    wrap.setAttribute("aria-labelledby", "charts-pretrade-h");
    var h = document.createElement("h2");
    h.id = "charts-pretrade-h";
    h.className = "visually-hidden";
    h.textContent = "Pre-trade checklist";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "pretrade-glance-line";
    var tone = document.createElement("span");
    tone.className = "pretrade-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Pre-trade";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var level = document.createElement("span");
    level.className = "pretrade-level " + (glance.tone || "flat");
    level.textContent = String(glance.level);
    line.appendChild(level);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var body = document.createElement("span");
    body.className = "pretrade-glance-body";
    var notes = glance.notes;
    if (notes && notes.length) {
      body.textContent = notes.join("; ");
    } else {
      body.textContent = String(glance.line || "");
    }
    line.appendChild(body);
    var sep3 = document.createElement("span");
    sep3.className = "pretrade-sep";
    sep3.setAttribute("aria-hidden", "true");
    sep3.textContent = "·";
    line.appendChild(sep3);
    var link = document.createElement("a");
    link.className = "pretrade-glance-link";
    link.href = deskAccountHref("/desk");
    link.textContent = "Overview →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Checklist beside charts — FAIL blocks buys; WARN is fee burn / cooldown.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderSoftAllowGlance(payload) {
    // Charts HTML already speaks fail-open soft-allows on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.soft-allow-glance")) return;
    var glance = payload && payload.soft_allow_glance;
    if (!glance || !glance.ready || !(glance.line_core || glance.line)) return;
    var wrap = document.createElement("section");
    wrap.className = "soft-allow-glance";
    wrap.setAttribute("aria-labelledby", "charts-soft-allow-h");
    var h = document.createElement("h2");
    h.id = "charts-soft-allow-h";
    h.className = "visually-hidden";
    h.textContent = "Fail-open soft-allows";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "soft-allow-glance-line";
    var tone = document.createElement("span");
    tone.className = "soft-allow-glance-tone " + (glance.tone || "warn");
    tone.textContent = "Soft-allow";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "soft-allow-glance-body";
    body.textContent = String(glance.line_core || glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "soft-allow-glance-link";
    link.href = deskAccountHref("/desk/ops#soft-h");
    link.textContent = "Ops memory →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (glance.soft_lean) {
      var leanWarn = !!glance.soft_lean_warn;
      var fold = document.createElement("details");
      fold.className = "soft-allow-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) fold.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("soft lean "));
      var foldMeta = document.createElement("span");
      foldMeta.className = "meta";
      foldMeta.textContent = glance.soft_lean_meta
        ? String(glance.soft_lean_meta)
        : "quiet";
      summary.appendChild(foldMeta);
      fold.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "soft-allow-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = String(glance.soft_lean);
      fold.appendChild(leanBody);
      wrap.appendChild(fold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Gate passed with missing data — not a hard block. Generation-clash and RS-gap lean under soft lean. Full list on Ops.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderBookRiskGlance(payload) {
    // Charts HTML already speaks Book risk on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.book-risk-glance")) return;
    var glance = payload && payload.book_risk_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "book-risk-glance";
    wrap.setAttribute("aria-labelledby", "charts-book-risk-h");
    var h = document.createElement("h2");
    h.id = "charts-book-risk-h";
    h.className = "visually-hidden";
    h.textContent = "Book risk";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "book-risk-glance-line";
    var tone = document.createElement("span");
    tone.className = "book-risk-glance-tone";
    tone.textContent = "Book";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var posture = document.createElement("span");
    posture.className = "risk-posture " + (glance.posture || "open");
    posture.textContent = String(glance.posture || "");
    line.appendChild(posture);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var body = document.createElement("span");
    body.className =
      "book-risk-glance-body" + (glance.concentration_warn ? " warn" : "");
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep3 = document.createElement("span");
    sep3.className = "pretrade-sep";
    sep3.setAttribute("aria-hidden", "true");
    sep3.textContent = "·";
    line.appendChild(sep3);
    var link = document.createElement("a");
    link.className = "book-risk-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Full book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Slots and posture beside charts — at_cap/overweight speak TP/SL live (no buys ≠ exits off). Full strip on Book.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderEntryGatesGlance(payload) {
    // Charts HTML already speaks Entry gates on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.entry-gates-glance")) return;
    var glance = payload && payload.entry_gates_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "entry-gates-glance";
    wrap.setAttribute("aria-labelledby", "charts-gates-h");
    var h = document.createElement("h2");
    h.id = "charts-gates-h";
    h.className = "visually-hidden";
    h.textContent = "Entry gates";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "entry-gates-glance-line";
    var tone = document.createElement("span");
    tone.className = "entry-gates-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Gates";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "entry-gates-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "entry-gates-glance-link";
    link.href = deskAccountHref("/desk/ops#cfg-h");
    link.textContent = "Ops knobs →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Soft entry filters beside charts — display only; flip toggles on Ops.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderCalmStreakGlance(payload) {
    // Charts HTML already speaks Paper calm streak on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.calm-streak-glance")) return;
    var glance = payload && payload.calm_streak_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "calm-streak-glance";
    wrap.setAttribute("aria-labelledby", "charts-calm-h");
    var h = document.createElement("h2");
    h.id = "charts-calm-h";
    h.className = "visually-hidden";
    h.textContent = "Paper calm streak";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "calm-streak-glance-line";
    var tone = document.createElement("span");
    tone.className = "calm-streak-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Calm";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "calm-streak-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "calm-streak-glance-link";
    link.href = deskAccountHref("/desk/ops#calm-h");
    link.textContent = "Ops calm →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (glance.window_a_sleeve_lean) {
      var sleeveWarn = !!glance.window_a_sleeve_warn;
      var sleeveFold = document.createElement("details");
      sleeveFold.className =
        "promote-sleeve-lean" + (sleeveWarn ? " warn" : "");
      if (sleeveWarn) sleeveFold.open = true;
      var sleeveSummary = document.createElement("summary");
      sleeveSummary.appendChild(document.createTextNode("sleeve lean "));
      var sleeveMeta = document.createElement("span");
      sleeveMeta.className = "meta";
      sleeveMeta.textContent = glance.window_a_sleeve_lean_meta
        ? String(glance.window_a_sleeve_lean_meta)
        : "quiet";
      sleeveSummary.appendChild(sleeveMeta);
      sleeveFold.appendChild(sleeveSummary);
      var sleeveBody = document.createElement("p");
      sleeveBody.className =
        "promote-sleeve-lean-body" + (sleeveWarn ? " warn" : "");
      sleeveBody.textContent = String(glance.window_a_sleeve_lean);
      sleeveFold.appendChild(sleeveBody);
      wrap.appendChild(sleeveFold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Promote compose-default unlock beside charts — calm ≠ edge; detail on Ops.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderMarkCoverageGlance(payload) {
    // Charts HTML already speaks Mark coverage on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.mark-coverage-glance")) return;
    var glance = payload && payload.mark_coverage;
    if (!glance || !glance.ready || !(glance.line || glance.bit)) return;
    var wrap = document.createElement("section");
    wrap.className = "mark-coverage-glance";
    wrap.setAttribute("aria-labelledby", "charts-marks-h");
    var h = document.createElement("h2");
    h.id = "charts-marks-h";
    h.className = "visually-hidden";
    h.textContent = "Price coverage";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "mark-coverage-glance-line";
    var tone = document.createElement("span");
    tone.className = "mark-coverage-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Marks";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "mark-coverage-glance-body";
    // Desk fold owns never-priced vs dormant lean — full `line` hid it in the wrap.
    body.textContent = String(glance.bit_core || glance.line || glance.bit);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "mark-coverage-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book marks →";
    line.appendChild(link);
    wrap.appendChild(line);
    var mixLean =
      typeof glance.out_mix_lean_line === "string"
        ? glance.out_mix_lean_line
        : "";
    if (mixLean) {
      var leanWarn = !!glance.out_mix_lean_fold_warn;
      var leanFold = document.createElement("details");
      leanFold.className =
        "mark-coverage-out-mix-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) leanFold.open = true;
      var leanSummary = document.createElement("summary");
      leanSummary.appendChild(document.createTextNode("out mix lean "));
      var leanMeta = document.createElement("span");
      leanMeta.className = "meta";
      leanMeta.textContent =
        typeof glance.out_mix_lean_meta === "string" &&
        glance.out_mix_lean_meta
          ? glance.out_mix_lean_meta
          : leanWarn
            ? "warn"
            : "quiet";
      leanSummary.appendChild(leanMeta);
      leanFold.appendChild(leanSummary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "mark-coverage-out-mix-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = mixLean;
      leanFold.appendChild(leanBody);
      wrap.appendChild(leanFold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Scan mark vs cost fallback beside charts. Live quotes stay on Book. Never-priced vs dormant lean sits under out mix lean. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPriceBarsGlance(payload) {
    // Charts HTML already speaks bar freshness on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.price-bars-glance")) return;
    var glance = payload && payload.price_bars_glance;
    if (!glance || !glance.ready || !(glance.line || glance.bit_core || glance.bit))
      return;
    var wrap = document.createElement("section");
    wrap.className = "price-bars-glance";
    wrap.setAttribute("aria-labelledby", "charts-price-bars-h");
    var h = document.createElement("h2");
    h.id = "charts-price-bars-h";
    h.className = "visually-hidden";
    h.textContent = "Relative price bar freshness";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "price-bars-glance-line";
    var tone = document.createElement("span");
    tone.className = "price-bars-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Bars";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "price-bars-glance-body";
    body.textContent = String(
      glance.line || glance.bit_core || glance.bit
    );
    line.appendChild(body);
    wrap.appendChild(line);
    if (glance.lean) {
      var leanWarn = !!glance.lean_warn;
      var leanFold = document.createElement("details");
      leanFold.className = "price-bars-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) leanFold.open = true;
      var leanSummary = document.createElement("summary");
      leanSummary.appendChild(document.createTextNode("bars lean "));
      var leanMeta = document.createElement("span");
      leanMeta.className = "meta";
      leanMeta.textContent = glance.lean_meta
        ? String(glance.lean_meta)
        : "quiet";
      leanSummary.appendChild(leanMeta);
      leanFold.appendChild(leanSummary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "price-bars-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = String(glance.lean);
      leanFold.appendChild(leanBody);
      wrap.appendChild(leanFold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Relative-price last daily close age across the book — legend still names each symbol. Display only; not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderLedgerHealthGlance(payload) {
    // Charts HTML already speaks Ledger health on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.ledger-health-glance")) return;
    var glance = payload && payload.ledger_health;
    if (!glance || !glance.ready || !(glance.line || glance.bit)) return;
    var wrap = document.createElement("section");
    wrap.className = "ledger-health-glance";
    wrap.setAttribute("aria-labelledby", "charts-ledger-h");
    var h = document.createElement("h2");
    h.id = "charts-ledger-h";
    h.className = "visually-hidden";
    h.textContent = "Ledger health";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "ledger-health-glance-line";
    var tone = document.createElement("span");
    tone.className = "ledger-health-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Ledger";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "ledger-health-glance-body";
    body.textContent = String(glance.line || glance.bit);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "ledger-health-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book ledger →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (typeof glance.lean === "string" && glance.lean) {
      var leanWarn = !!glance.lean_warn;
      var leanFold = document.createElement("details");
      leanFold.className = "ledger-short-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) leanFold.open = true;
      var leanSummary = document.createElement("summary");
      leanSummary.appendChild(document.createTextNode("ledger lean "));
      var leanMeta = document.createElement("span");
      leanMeta.className = "meta";
      leanMeta.textContent =
        typeof glance.lean_meta === "string" && glance.lean_meta
          ? glance.lean_meta
          : leanWarn
            ? "warn"
            : "quiet";
      leanSummary.appendChild(leanMeta);
      leanFold.appendChild(leanSummary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "ledger-short-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = glance.lean;
      leanFold.appendChild(leanBody);
      wrap.appendChild(leanFold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "portfolio.json and trades.jsonl parse check. Bad lines are named. Good rows stay. Short refuse vs long and skipped vs usable lean sit under ledger lean. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPromoteAbGlance(payload) {
    // Charts HTML already speaks Window A Close honesty on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.promote-ab-glance")) return;
    var glance = payload && payload.promote_ab_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "promote-ab-glance";
    wrap.setAttribute("aria-labelledby", "charts-promote-ab-h");
    var h = document.createElement("h2");
    h.id = "charts-promote-ab-h";
    h.className = "visually-hidden";
    h.textContent = "Promote A/B";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "promote-ab-glance-line";
    var tone = document.createElement("span");
    tone.className = "promote-ab-glance-tone " + (glance.tone || "flat");
    tone.textContent = "A/B";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "promote-ab-glance-body";
    body.textContent = String(glance.summary_line || glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "promote-ab-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-promote");
    link.textContent = "Ops promote →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (glance.a_sleeve_lean) {
      var abSleeveWarn = !!glance.a_sleeve_warn;
      var abSleeveFold = document.createElement("details");
      abSleeveFold.className =
        "promote-sleeve-lean" + (abSleeveWarn ? " warn" : "");
      if (abSleeveWarn) abSleeveFold.open = true;
      var abSleeveSummary = document.createElement("summary");
      abSleeveSummary.appendChild(document.createTextNode("sleeve lean "));
      var abSleeveMeta = document.createElement("span");
      abSleeveMeta.className = "meta";
      abSleeveMeta.textContent = glance.a_sleeve_lean_meta
        ? String(glance.a_sleeve_lean_meta)
        : "quiet";
      abSleeveSummary.appendChild(abSleeveMeta);
      abSleeveFold.appendChild(abSleeveSummary);
      var abSleeveBody = document.createElement("p");
      abSleeveBody.className =
        "promote-sleeve-lean-body" + (abSleeveWarn ? " warn" : "");
      abSleeveBody.textContent = String(glance.a_sleeve_lean);
      abSleeveFold.appendChild(abSleeveBody);
      wrap.appendChild(abSleeveFold);
    }
    if (glance.honesty_line) {
      var details = document.createElement("details");
      details.className = "promote-honesty";
      details.id = "promote-honesty";
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("Close honesty "));
      var meta = document.createElement("span");
      meta.className = "meta";
      var warns = Array.isArray(glance.honesty_warns)
        ? glance.honesty_warns
        : [];
      var foldN =
        typeof glance.honesty_fold_count === "number"
          ? glance.honesty_fold_count
          : 0;
      var folds = Array.isArray(glance.honesty_folds)
        ? glance.honesty_folds
        : [];
      if (warns.length) {
        var warnWord = document.createElement("span");
        warnWord.className = "warn";
        warnWord.textContent = "warn";
        meta.appendChild(warnWord);
        var hotN =
          typeof glance.honesty_warn_count === "number"
            ? glance.honesty_warn_count
            : warns.length;
        var ofTotal = foldN > 0 ? " of " + foldN : "";
        var quietFolds = Array.isArray(glance.honesty_quiet_folds)
          ? glance.honesty_quiet_folds
          : [];
        var warnNamed = Array.isArray(glance.honesty_warn_named)
          ? glance.honesty_warn_named
          : warns;
        var quietNamed = Array.isArray(glance.honesty_quiet_named)
          ? glance.honesty_quiet_named
          : quietFolds;
        var quietN =
          typeof glance.honesty_quiet_fold_count === "number"
            ? glance.honesty_quiet_fold_count
            : quietFolds.length;
        var quietUnit = quietN === 1 ? " fold" : " folds";
        var quietTail = "";
        if (quietFolds.length > 0) {
          quietTail =
            " · quiet · " + quietN + quietUnit + " · " + quietNamed.join(" · ");
        } else if (foldN > 0 && quietN === 0) {
          // All-hot: empty remainder stays visible (Policy honesty quiet · 0).
          quietTail = " · quiet · 0 folds";
        }
        meta.appendChild(
          document.createTextNode(
            " · " +
              hotN +
              " hot" +
              ofTotal +
              " · " +
              warnNamed.join(" · ") +
              quietTail
          )
        );
      } else if (folds.length > 0) {
        var foldNamed = Array.isArray(glance.honesty_fold_named)
          ? glance.honesty_fold_named
          : folds;
        var calmUnit = folds.length === 1 ? " fold" : " folds";
        meta.textContent =
          "quiet · " + folds.length + calmUnit + " · " + foldNamed.join(" · ");
      } else if (foldN > 0) {
        meta.textContent =
          "quiet · " + foldN + (foldN === 1 ? " fold" : " folds");
      } else {
        meta.textContent = "quiet";
      }
      summary.appendChild(meta);
      details.open = warns.length > 0;
      details.appendChild(summary);
      var note = document.createElement("p");
      note.className = "sub";
      note.textContent =
        "Warn only. The short line above is the Window A decision. Not a gate.";
      details.appendChild(note);
      var core = glance.honesty_core ? String(glance.honesty_core) : "";
      var fees = glance.fees_line ? String(glance.fees_line) : "";
      var polarity = glance.polarity_line ? String(glance.polarity_line) : "";
      var kelly = glance.kelly_line ? String(glance.kelly_line) : "";
      var streaks = glance.streak_line ? String(glance.streak_line) : "";
      var exitMix = glance.exit_mix_line ? String(glance.exit_mix_line) : "";
      var euros = glance.exit_euro_line ? String(glance.exit_euro_line) : "";
      var pressure = glance.fee_pressure_line
        ? String(glance.fee_pressure_line)
        : "";
      var alignNest = glance.align_nest_line
        ? String(glance.align_nest_line)
        : "";
      var alignDeep = glance.align_deep_line
        ? String(glance.align_deep_line)
        : "";
      var edge = glance.edge_line ? String(glance.edge_line) : "";
      var foldMetaMap =
        glance.honesty_fold_meta && typeof glance.honesty_fold_meta === "object"
          ? glance.honesty_fold_meta
          : {};
      function appendHonestyFold(className, title, metaText, noteText, body, label) {
        if (!body) return;
        var hot = warns.indexOf(label) !== -1;
        var fold = document.createElement("details");
        fold.className = "promote-honesty " + className + (hot ? " warn" : "");
        fold.open = hot;
        var foldSummary = document.createElement("summary");
        foldSummary.appendChild(document.createTextNode(title + " "));
        var foldMeta = document.createElement("span");
        foldMeta.className = "meta";
        var chip = foldMetaMap[label] ? String(foldMetaMap[label]) : "";
        foldMeta.textContent = chip || metaText;
        foldSummary.appendChild(foldMeta);
        fold.appendChild(foldSummary);
        var foldNote = document.createElement("p");
        foldNote.className = "sub";
        foldNote.textContent = noteText;
        fold.appendChild(foldNote);
        var foldWeight = document.createElement("p");
        foldWeight.className = "weight";
        foldWeight.textContent = body;
        fold.appendChild(foldWeight);
        details.appendChild(fold);
      }
      if (
        core ||
        (!fees &&
          !polarity &&
          !pressure &&
          !alignNest &&
          !alignDeep &&
          !euros &&
          !exitMix &&
          !kelly &&
          !streaks &&
          !edge)
      ) {
        var weight = document.createElement("p");
        weight.className = "weight";
        weight.textContent = core || String(glance.honesty_line);
        details.appendChild(weight);
      }
      appendHonestyFold(
        "promote-fees",
        "Fees",
        "quiet",
        "Window fees versus realized. Warn only. Not a gate.",
        fees,
        "fees"
      );
      appendHonestyFold(
        "promote-polarity",
        "Polarity",
        "quiet",
        "How the closes split. Warn only. Not a gate.",
        polarity,
        "polarity"
      );
      appendHonestyFold(
        "promote-edge",
        "Edge",
        "quiet",
        "Close quality after fees. Warn only. Not a gate.",
        edge,
        "edge"
      );
      appendHonestyFold(
        "promote-kelly",
        "Kelly",
        "quiet",
        "Full, half, and quarter Kelly versus the cash slice. Warn only. Not a gate.",
        kelly,
        "Kelly"
      );
      appendHonestyFold(
        "promote-streaks",
        "Streaks",
        "quiet",
        "Newest and past close runs, plus flat sells. Warn only. Not a gate.",
        streaks,
        "streaks"
      );
      appendHonestyFold(
        "promote-exit-mix",
        "Exit mix",
        "quiet",
        "Which close reasons fired (counts, not euros). Warn only. Not a gate.",
        exitMix,
        "exit mix"
      );
      appendHonestyFold(
        "promote-exit-euros",
        "Exit euros",
        "quiet",
        "Which close reason owns the euros. Warn only. Not a gate.",
        euros,
        "exit euros"
      );
      appendHonestyFold(
        "promote-fee-pressure",
        "Fee pressure",
        "quiet",
        "Clash leftover fees versus window fees. Warn only. Not a gate.",
        pressure,
        "fee pressure"
      );
      appendHonestyFold(
        "promote-align-nest",
        "Align nest",
        "quiet",
        "Nested align cascade after first share vs Δ. Warn only. Not a gate.",
        alignNest,
        "align nest"
      );
      appendHonestyFold(
        "promote-align-deep",
        "Align deep",
        "quiet",
        "Second nest after nested share vs Δ align. Warn only. Not a gate.",
        alignDeep,
        "align deep"
      );
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Fee-adjusted A/B window beside charts — do not flip promote mid-window. Not edge.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }


  function renderCryptoPolicyGlance(payload) {
    // Charts HTML already speaks crypto policy on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.crypto-policy-glance")) return;
    var glance = payload && payload.crypto_policy_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "crypto-policy-glance";
    wrap.setAttribute("aria-labelledby", "charts-crypto-h");
    var h = document.createElement("h2");
    h.id = "charts-crypto-h";
    h.className = "visually-hidden";
    h.textContent = "Crypto policy";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "crypto-policy-glance-line";
    var tone = document.createElement("span");
    tone.className = "crypto-policy-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Crypto";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "crypto-policy-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "crypto-policy-glance-link";
    link.href = deskAccountHref("/desk/screener#crypto-h");
    link.textContent = "Screener crypto →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Live crypto beside charts — BTC/ETH only · one slot · ±10% exits. Leaders ≠ auto-buy.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderExitPolicyGlance(payload) {
    // Charts HTML already speaks exit policy on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.exit-policy-glance")) return;
    var glance = payload && payload.exit_policy_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "exit-policy-glance";
    wrap.setAttribute("aria-labelledby", "charts-exit-h");
    var h = document.createElement("h2");
    h.id = "charts-exit-h";
    h.className = "visually-hidden";
    h.textContent = "Stock exits";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "exit-policy-glance-line";
    var tone = document.createElement("span");
    tone.className = "exit-policy-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Exits";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "exit-policy-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "exit-policy-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Stock exits beside charts — TP +8% / SL -5% → RR 1.6 · rotate ≥+5%. Not ATR.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderEarningsBlackoutGlance(payload) {
    // Charts HTML already speaks earnings blackout on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.earnings-blackout-glance")) return;
    var glance = payload && payload.earnings_blackout_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "earnings-blackout-glance";
    wrap.setAttribute("aria-labelledby", "charts-earnings-h");
    var h = document.createElement("h2");
    h.id = "charts-earnings-h";
    h.className = "visually-hidden";
    h.textContent = "Earnings blackout";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "earnings-blackout-glance-line";
    var tone = document.createElement("span");
    tone.className = "earnings-blackout-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Earnings";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "earnings-blackout-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "earnings-blackout-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Stock blackout beside charts — 2d/1d; empty Yahoo → allow (suspect); crypto exempt.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderAiModeGlance(payload) {
    // Charts HTML already speaks AI mode on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.ai-mode-glance")) return;
    var glance = payload && payload.ai_mode_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "ai-mode-glance";
    wrap.setAttribute("aria-labelledby", "charts-ai-h");
    var h = document.createElement("h2");
    h.id = "charts-ai-h";
    h.className = "visually-hidden";
    h.textContent = "AI mode";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "ai-mode-glance-line";
    var tone = document.createElement("span");
    tone.className = "ai-mode-glance-tone " + (glance.tone || "flat");
    tone.textContent = "AI";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "ai-mode-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "ai-mode-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-ai-mode");
    link.textContent = "Ops AI →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "AI path beside charts — off / validate / full + multi-role. Rules first. TP/SL live so LLM path ≠ exits off.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderAiRolesGlance(payload) {
    // Charts HTML already speaks AI roles on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.ai-roles-glance")) return;
    var glance = payload && payload.ai_roles_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "ai-roles-glance";
    wrap.setAttribute("aria-labelledby", "charts-ai-roles-h");
    var h = document.createElement("h2");
    h.id = "charts-ai-roles-h";
    h.className = "visually-hidden";
    h.textContent = "AI multi-role research contract";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "ai-roles-glance-line";
    var tone = document.createElement("span");
    tone.className = "ai-roles-glance-tone " + (glance.tone || "roles");
    tone.textContent = "Roles";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "ai-roles-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "ai-roles-glance-link";
    link.href = deskAccountHref("/desk/ideas");
    link.textContent = "Ideas →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Multi-role beside charts — bull/bear/risk; disagreement or risk veto → HOLD. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderLayaGlance(payload) {
    // Charts HTML already speaks LAYA on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.laya-glance")) return;
    var glance = payload && payload.laya_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "laya-glance";
    wrap.setAttribute("aria-labelledby", "charts-laya-h");
    var h = document.createElement("h2");
    h.id = "charts-laya-h";
    h.className = "visually-hidden";
    h.textContent = "LAYA System-1 advisory";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "laya-glance-line";
    var tone = document.createElement("span");
    tone.className = "laya-glance-tone " + (glance.tone || "off");
    tone.textContent = "LAYA";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "laya-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "laya-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-ai-mode");
    link.textContent = "Ops AI →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Optional LAYA/JEV beside charts — last row vs scan clock; clash when they disagree. Fail-open; not a buy gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderAiDebateGlance(payload) {
    // Charts HTML already speaks AI debate memory on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.ai-debate-glance")) return;
    var glance = payload && payload.ai_debate_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "ai-debate-glance";
    wrap.setAttribute("aria-labelledby", "charts-ai-debate-h");
    var h = document.createElement("h2");
    h.id = "charts-ai-debate-h";
    h.className = "visually-hidden";
    h.textContent = "AI debate memory";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "ai-debate-glance-line";
    var tone = document.createElement("span");
    tone.className = "ai-debate-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Debates";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "ai-debate-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "ai-debate-glance-link";
    link.href = deskAccountHref("/desk/ideas#debate-h");
    link.textContent = "Ideas debates →";
    line.appendChild(link);
    wrap.appendChild(line);
    var cascade = glance.debate_cascade ? String(glance.debate_cascade) : "";
    if (cascade) {
      var cascadeWarn = !!glance.debate_cascade_warn;
      var details = document.createElement("details");
      details.className = "ai-debate-cascade" + (cascadeWarn ? " warn" : "");
      if (cascadeWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("debate lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = cascadeWarn ? "warn" : "clipped";
      summary.appendChild(meta);
      details.appendChild(summary);
      var cascadeBody = document.createElement("p");
      cascadeBody.className =
        "ai-debate-cascade-body" + (cascadeWarn ? " warn" : "");
      cascadeBody.textContent = cascade;
      details.appendChild(cascadeBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Validate memory beside charts — BUY/HOLD/SELL + gated + unavailable share/lean/Δ/lead + age vs scan clock; clash when they disagree. Ideas keeps transcripts. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderAiValidateScopeGlance(payload) {
    // Charts HTML already speaks AI validate scope on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.ai-validate-scope-glance")) return;
    var glance = payload && payload.ai_validate_scope_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "ai-validate-scope-glance";
    wrap.setAttribute("aria-labelledby", "charts-ai-scope-h");
    var h = document.createElement("h2");
    h.id = "charts-ai-scope-h";
    h.className = "visually-hidden";
    h.textContent = "AI validate scope";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "ai-validate-scope-glance-line";
    var tone = document.createElement("span");
    tone.className = "ai-validate-scope-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Scope";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "ai-validate-scope-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "ai-validate-scope-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-ai-mode");
    link.textContent = "Ops AI →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Top-N LLM scope beside charts — rest keep scanner score. TP/SL live so LLM drop ≠ exits off. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderSessionGlance(payload) {
    // Charts HTML already speaks session mode on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.session-glance")) return;
    var glance = payload && payload.session_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "session-glance";
    wrap.setAttribute("aria-labelledby", "charts-session-h");
    var h = document.createElement("h2");
    h.id = "charts-session-h";
    h.className = "visually-hidden";
    h.textContent = "Session mode";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "session-glance-line";
    var tone = document.createElement("span");
    tone.className = "session-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Session";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "session-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "session-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "US session beside charts — weekend is crypto-only. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderEquityHoursGlance(payload) {
    // Charts HTML already speaks equity hours on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.equity-hours-glance")) return;
    var glance = payload && payload.equity_hours_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "equity-hours-glance";
    wrap.setAttribute("aria-labelledby", "charts-equity-hours-h");
    var h = document.createElement("h2");
    h.id = "charts-equity-hours-h";
    h.className = "visually-hidden";
    h.textContent = "Equity cash hours";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "equity-hours-glance-line";
    var tone = document.createElement("span");
    tone.className = "equity-hours-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Hours";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "equity-hours-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "equity-hours-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (glance.venue_chips_line || (glance.venue_chips && glance.venue_chips.length)) {
      var chipsRow = document.createElement("p");
      chipsRow.className = "equity-hours-venue-chips";
      chipsRow.setAttribute("aria-label", "Venue session chips");
      var chips = Array.isArray(glance.venue_chips) ? glance.venue_chips : [];
      if (chips.length) {
        var cashLabel = document.createElement("span");
        cashLabel.className = "equity-hours-venue-group";
        cashLabel.textContent = "Cash";
        chipsRow.appendChild(cashLabel);
        chips.forEach(function (chip) {
          if (!chip || chip.group !== "cash") return;
          var el = document.createElement("span");
          el.className =
            "equity-hours-venue-chip " + String(chip.status || "");
          el.textContent = String(chip.label || chip.id || "");
          chipsRow.appendChild(el);
        });
        var cryptoLabel = document.createElement("span");
        cryptoLabel.className = "equity-hours-venue-group";
        cryptoLabel.textContent = "Crypto";
        chipsRow.appendChild(cryptoLabel);
        chips.forEach(function (chip) {
          if (!chip || chip.group !== "crypto") return;
          var el = document.createElement("span");
          el.className =
            "equity-hours-venue-chip " + String(chip.status || "");
          el.textContent = String(chip.label || chip.id || "");
          chipsRow.appendChild(el);
        });
      } else {
        var chipsBody = document.createElement("span");
        chipsBody.className = "equity-hours-venue-chips-body";
        chipsBody.textContent = String(glance.venue_chips_line);
        chipsRow.appendChild(chipsBody);
      }
      wrap.appendChild(chipsRow);
    }
    if (glance.inactive_line) {
      var inactiveWarn = !!glance.inactive_warn;
      var fold = document.createElement("details");
      fold.className =
        "equity-hours-inactive" + (inactiveWarn ? " warn" : "");
      if (inactiveWarn) fold.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("inactive "));
      var foldMeta = document.createElement("span");
      foldMeta.className = "meta";
      foldMeta.textContent = glance.inactive_meta
        ? String(glance.inactive_meta)
        : "closed";
      summary.appendChild(foldMeta);
      fold.appendChild(summary);
      var foldBody = document.createElement("p");
      foldBody.className =
        "equity-hours-inactive-body" + (inactiveWarn ? " warn" : "");
      foldBody.textContent = String(glance.inactive_line);
      fold.appendChild(foldBody);
      var foldSub = document.createElement("p");
      foldSub.className = "sub";
      foldSub.textContent =
        "Closed cash sessions — crypto stays on the active line. Not a gate.";
      fold.appendChild(foldSub);
      wrap.appendChild(fold);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Live US vs Xetra beside charts — .DE is not US hours; crypto 24/7. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderBreakoutGuardGlance(payload) {
    // Charts HTML already speaks breakout guards on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.breakout-guard-glance")) return;
    var glance = payload && payload.breakout_guard_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "breakout-guard-glance";
    wrap.setAttribute("aria-labelledby", "charts-breakout-h");
    var h = document.createElement("h2");
    h.id = "charts-breakout-h";
    h.className = "visually-hidden";
    h.textContent = "Breakout entry guards";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "breakout-guard-glance-line";
    var tone = document.createElement("span");
    tone.className = "breakout-guard-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Breakout";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "breakout-guard-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "breakout-guard-glance-link";
    link.href = deskAccountHref("/desk/screener#brk-h");
    link.textContent = "Breakouts →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Breakout entry guards beside charts — AI BUY · LOW blocked · pullback. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }


  function renderLossRotationGlance(payload) {
    // Charts HTML already speaks no-loss-rotation on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.loss-rotation-glance")) return;
    var glance = payload && payload.loss_rotation_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "loss-rotation-glance";
    wrap.setAttribute("aria-labelledby", "charts-loss-rot-h");
    var h = document.createElement("h2");
    h.id = "charts-loss-rot-h";
    h.className = "visually-hidden";
    h.textContent = "Loss rotation policy";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "loss-rotation-glance-line";
    var tone = document.createElement("span");
    tone.className = "loss-rotation-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Rotate";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "loss-rotation-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "loss-rotation-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "No loss-rotation beside charts — TP/SL live (losers stay ≠ exits off); rotate winners only. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }


  function renderStaleRotationGlance(payload) {
    // Charts HTML already speaks stale rotation on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.stale-rotation-glance")) return;
    var glance = payload && payload.stale_rotation_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "stale-rotation-glance";
    wrap.setAttribute("aria-labelledby", "charts-stale-rot-h");
    var h = document.createElement("h2");
    h.id = "charts-stale-rot-h";
    h.className = "visually-hidden";
    h.textContent = "Stale rotation policy";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "stale-rotation-glance-line";
    var tone = document.createElement("span");
    tone.className = "stale-rotation-glance-tone " + (glance.tone || "stale");
    tone.textContent = "Stale";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "stale-rotation-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "stale-rotation-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Stale rotation beside charts — TP/SL live (winners-only ≠ exits off); off full scan list + top-N replacement. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }


  function renderBookPostureGlance(payload) {
    // Charts HTML already speaks Book posture on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.book-posture-glance")) return;
    var glance = payload && payload.book_posture_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "book-posture-glance";
    wrap.setAttribute("aria-labelledby", "charts-book-posture-h");
    var h = document.createElement("h2");
    h.id = "charts-book-posture-h";
    h.className = "visually-hidden";
    h.textContent = "Book posture";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "book-posture-glance-line";
    var tone = document.createElement("span");
    tone.className = "book-posture-glance-tone " + (glance.tone || "posture");
    tone.textContent = "Posture";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "book-posture-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "book-posture-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Live posture beside charts — open/at_cap/overweight vs max; at_cap/overweight speak TP/SL live (no buys ≠ exits off); Book shows next trim when overweight.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderJunkFilterGlance(payload) {
    // Charts HTML already speaks junk filters on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.junk-filter-glance")) return;
    var glance = payload && payload.junk_filter_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "junk-filter-glance";
    wrap.setAttribute("aria-labelledby", "charts-junk-h");
    var h = document.createElement("h2");
    h.id = "charts-junk-h";
    h.className = "visually-hidden";
    h.textContent = "Junk and noise filters";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "junk-filter-glance-line";
    var tone = document.createElement("span");
    tone.className = "junk-filter-glance-tone " + (glance.tone || "filter");
    tone.textContent = "Filter";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "junk-filter-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "junk-filter-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Junk/noise filters beside charts — no stables/leveraged; crypto ≥ $1. Display only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderUniverseDiscoveryGlance(payload) {
    // Charts HTML already speaks universe discovery on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.universe-discovery-glance")) return;
    var glance = payload && payload.universe_discovery_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "universe-discovery-glance";
    wrap.setAttribute("aria-labelledby", "charts-universe-h");
    var h = document.createElement("h2");
    h.id = "charts-universe-h";
    h.className = "visually-hidden";
    h.textContent = "Universe discovery";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "universe-discovery-glance-line";
    var tone = document.createElement("span");
    tone.className = "universe-discovery-glance-tone " + (glance.tone || "discover");
    tone.textContent = "Universe";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "universe-discovery-glance-body";
    body.textContent = String(glance.line_core || glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "universe-discovery-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    function leanText(value) {
      return typeof value === "string" ? value : "";
    }
    function appendLean(label, text, warn, foldClass, bodyClass, metaLabel, openFold) {
      if (typeof text !== "string" || !text) return;
      var details = document.createElement("details");
      details.className = foldClass + (warn ? " warn" : "");
      if (openFold || warn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode(label + " "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = metaLabel || "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className = bodyClass + (warn ? " warn" : "");
      leanBody.textContent = text;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    appendLean(
      "mix lean",
      leanText(glance.mix_lean),
      !!glance.mix_lean_warn,
      "universe-mix-lean",
      "universe-mix-lean-body",
      leanText(glance.mix_lean_meta) || "quiet"
    );
    appendLean(
      "claim lean",
      leanText(glance.claim_lean),
      !!glance.claim_lean_warn,
      "universe-claim-lean",
      "universe-claim-lean-body",
      leanText(glance.claim_lean_meta) ||
        (glance.claim_lean_warn ? "warn" : "quiet"),
      !!glance.claim_lean_open
    );
    appendLean(
      "prior lean",
      leanText(glance.yahoo_prior_vs_book),
      !!glance.yahoo_prior_vs_book_warn,
      "universe-prior-lean",
      "universe-prior-lean-body",
      glance.yahoo_prior_vs_book_warn ? "warn" : "quiet"
    );
    appendLean(
      "empty lean",
      leanText(glance.yahoo_empty_missing_vs_present),
      !!glance.yahoo_empty_missing_vs_present_warn,
      "universe-empty-lean",
      "universe-empty-lean-body",
      glance.yahoo_empty_missing_vs_present_warn ? "warn" : "quiet"
    );
    appendLean(
      "error lean",
      leanText(glance.error_lean),
      !!glance.error_lean_warn,
      "universe-error-lean",
      "universe-error-lean-body",
      leanText(glance.error_lean_meta) || "quiet"
    );
    appendLean(
      "streak lean",
      leanText(glance.streak_lean),
      !!glance.streak_lean_warn,
      "universe-streak-lean",
      "universe-streak-lean-body",
      leanText(glance.streak_lean_meta) || "quiet"
    );
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Universe discovery beside charts — Yahoo movers cache age vs 24h; empty/blocked Yahoo reuses seed, names fail age, and retries next scan; mix, claim, prior, empty, error, and streak lean fold under the primary line; not auto-buy.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderAtrDisplayGlance(payload) {
    // Charts HTML already speaks ATR display on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.atr-display-glance")) return;
    var glance = payload && payload.atr_display_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "atr-display-glance";
    wrap.setAttribute("aria-labelledby", "charts-atr-h");
    var h = document.createElement("h2");
    h.id = "charts-atr-h";
    h.className = "visually-hidden";
    h.textContent = "ATR display-only policy";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "atr-display-glance-line";
    var tone = document.createElement("span");
    tone.className = "atr-display-glance-tone " + (glance.tone || "display");
    tone.textContent = "ATR";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "atr-display-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "atr-display-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Missing vol → soft n/a (display), not refuse. Live exits use TP/SL — not ATR.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderEntrySlotsGlance(payload) {
    // Charts HTML already speaks entry slots on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.entry-slots-glance")) return;
    var glance = payload && payload.entry_slots_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "entry-slots-glance";
    wrap.setAttribute("aria-labelledby", "charts-entry-slots-h");
    var h = document.createElement("h2");
    h.id = "charts-entry-slots-h";
    h.className = "visually-hidden";
    h.textContent = "Entry slot ranking";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "entry-slots-glance-line";
    var tone = document.createElement("span");
    tone.className = "entry-slots-glance-tone " + (glance.tone || "slots");
    tone.textContent = "Slots";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "entry-slots-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "entry-slots-glance-link";
    link.href = deskAccountHref("/desk/screener");
    link.textContent = "Screener →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Entry ranking beside charts — stock score band + crypto/stock interleave. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPromoteContractGlance(payload) {
    // Charts HTML already speaks promote contract on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.promote-contract-glance")) return;
    var glance = payload && payload.promote_contract_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "promote-contract-glance";
    wrap.setAttribute("aria-labelledby", "charts-promote-contract-h");
    var h = document.createElement("h2");
    h.id = "charts-promote-contract-h";
    h.className = "visually-hidden";
    h.textContent = "Promote entry contract";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "promote-contract-glance-line";
    var tone = document.createElement("span");
    tone.className = "promote-contract-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Promote";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "promote-contract-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "promote-contract-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-promote");
    link.textContent = "Ops promote →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Promote beside charts — entry veto only; exits stay exit_policy. Not a new gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderGateRolesGlance(payload) {
    // Charts HTML already speaks gate roles on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.gate-roles-glance")) return;
    var glance = payload && payload.gate_roles_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "gate-roles-glance";
    wrap.setAttribute("aria-labelledby", "charts-gate-roles-h");
    var h = document.createElement("h2");
    h.id = "charts-gate-roles-h";
    h.className = "visually-hidden";
    h.textContent = "Entry gate roles";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "gate-roles-glance-line";
    var tone = document.createElement("span");
    tone.className = "gate-roles-glance-tone " + (glance.tone || "roles");
    tone.textContent = "Roles";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "gate-roles-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "gate-roles-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-regime");
    link.textContent = "Ops gates →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Gate roles beside charts — regime abs · RS rel · breadth scan A/D; soft-on speaks TP/SL live; starve→RS off first.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderGateParamsGlance(payload) {
    // Charts HTML already speaks gate params on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.gate-params-glance")) return;
    var glance = payload && payload.gate_params_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "gate-params-glance";
    wrap.setAttribute("aria-labelledby", "charts-gate-params-h");
    var h = document.createElement("h2");
    h.id = "charts-gate-params-h";
    h.className = "visually-hidden";
    h.textContent = "Entry gate parameters";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "gate-params-glance-line";
    var tone = document.createElement("span");
    tone.className = "gate-params-glance-tone " + (glance.tone || "params");
    tone.textContent = "Params";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "gate-params-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "gate-params-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-regime");
    link.textContent = "Ops gates →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Gate params beside charts — SMA / RS≥SPY×/BTC (equity cross-market + crypto Binance) / scan A/D mins; soft-on speaks TP/SL live; fail-open. Display only.";
    if (glance.rs_equity_cross_market_bit || glance.rs_dual_ladder_bit) {
      line.title =
        String(glance.stock_benchmark_identity || "SPY · ETF proxy · not ^GSPC") +
        " · " +
        String(glance.rs_equity_cross_market_bit || "US+Xetra vs SPY") +
        " · " +
        String(glance.rs_crypto_bench_label || "BTCUSDT·BN") +
        " · " +
        String(
          glance.crypto_benchmark_identity || "BTCUSDT · Binance pair · not BTC-USD"
        );
    }
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

    function renderBookLimitsGlance(payload) {
    // Charts HTML already speaks book limits on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.book-limits-glance")) return;
    var glance = payload && payload.book_limits_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "book-limits-glance";
    wrap.setAttribute("aria-labelledby", "charts-book-limits-h");
    var h = document.createElement("h2");
    h.id = "charts-book-limits-h";
    h.className = "visually-hidden";
    h.textContent = "Book limits";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "book-limits-glance-line";
    var tone = document.createElement("span");
    tone.className = "book-limits-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Book";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "book-limits-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "book-limits-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-max-pos");
    link.textContent = "Ops book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Slots · min hold · fee preset beside charts — packaging ≠ edge. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderRebuyCooldownGlance(payload) {
    // Charts HTML already speaks rebuy cooldown on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.rebuy-cooldown-glance")) return;
    var glance = payload && payload.rebuy_cooldown_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "rebuy-cooldown-glance";
    wrap.setAttribute("aria-labelledby", "charts-rebuy-h");
    var h = document.createElement("h2");
    h.id = "charts-rebuy-h";
    h.className = "visually-hidden";
    h.textContent = "Rebuy cooldown";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "rebuy-cooldown-glance-line";
    var tone = document.createElement("span");
    tone.className = "rebuy-cooldown-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Rebuy";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "rebuy-cooldown-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "rebuy-cooldown-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-min-hold");
    link.textContent = "Ops hold →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Same-symbol rebuy lock beside charts — SCHW flip-flop / fee lesson. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderDailyLossGlance(payload) {
    // Charts HTML already speaks daily loss halt on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.daily-loss-glance")) return;
    var glance = payload && payload.daily_loss_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "daily-loss-glance";
    wrap.setAttribute("aria-labelledby", "charts-day-loss-h");
    var h = document.createElement("h2");
    h.id = "charts-day-loss-h";
    h.className = "visually-hidden";
    h.textContent = "Daily loss halt";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "daily-loss-glance-line";
    var tone = document.createElement("span");
    tone.className = "daily-loss-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Day loss";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "daily-loss-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "daily-loss-glance-link";
    link.href = deskAccountHref("/desk#pretrade-h");
    link.textContent = "Pre-trade →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "UTC-day realized vs -2% halt beside charts — headroom before FAIL. Soft buy block only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderConcentrationGlance(payload) {
    // Charts HTML already speaks Conc on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.concentration-glance")) return;
    var glance = payload && payload.concentration_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "concentration-glance";
    wrap.setAttribute("aria-labelledby", "charts-conc-h");
    var h = document.createElement("h2");
    h.id = "charts-conc-h";
    h.className = "visually-hidden";
    h.textContent = "Concentration";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "concentration-glance-line";
    var tone = document.createElement("span");
    tone.className = "concentration-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Conc";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className =
      "concentration-glance-body" + (glance.warn ? " warn" : "");
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "concentration-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (typeof glance.lean === "string" && glance.lean) {
      var leanWarn = !!glance.lean_warn;
      var details = document.createElement("details");
      details.className =
        "concentration-funds-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("conc lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof glance.lean_meta === "string" && glance.lean_meta
          ? glance.lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "concentration-funds-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = glance.lean;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Largest name vs 30% entry cap beside charts — WARN speaks TP/SL live (size block ≠ exits off). Funds clash/align sits under conc lean. Soft fill limit only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderListedFundOverlapGlance(payload) {
    // Charts HTML already speaks listed fund overlap on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.listed-fund-overlap-glance")) return;
    var glance = payload && payload.listed_fund_overlap_glance;
    if (!glance || !glance.ready) return;
    var bodyText =
      typeof glance.line === "string" && glance.line
        ? glance.line
        : typeof glance.bit_core === "string"
          ? glance.bit_core
          : "";
    if (!bodyText) return;
    var wrap = document.createElement("section");
    wrap.className = "listed-fund-overlap-glance";
    wrap.setAttribute("aria-labelledby", "charts-funds-h");
    var h = document.createElement("h2");
    h.id = "charts-funds-h";
    h.className = "visually-hidden";
    h.textContent = "Listed fund overlap";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "listed-fund-overlap-glance-line";
    var tone = document.createElement("span");
    tone.className =
      "listed-fund-overlap-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Funds";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className =
      "listed-fund-overlap-glance-body" + (glance.warn ? " warn" : "");
    body.textContent = bodyText;
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "listed-fund-overlap-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    if (typeof glance.lean === "string" && glance.lean) {
      var leanWarn = !!glance.lean_warn;
      var details = document.createElement("details");
      details.className =
        "listed-fund-overlap-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("funds lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof glance.lean_meta === "string" && glance.lean_meta
          ? glance.lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "listed-fund-overlap-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = glance.lean;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Same-theme ETF/ETC doubles beside charts — gold, silver, US equity. Vs-other / ownership / Conc sit under funds lean. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPostSlCooldownGlance(payload) {
    // Charts HTML already speaks post-SL cooldown on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.post-sl-cooldown-glance")) return;
    var glance = payload && payload.post_sl_cooldown_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "post-sl-cooldown-glance";
    wrap.setAttribute("aria-labelledby", "charts-post-sl-h");
    var h = document.createElement("h2");
    h.id = "charts-post-sl-h";
    h.className = "visually-hidden";
    h.textContent = "Post stop-loss cooldown";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "post-sl-cooldown-glance-line";
    var tone = document.createElement("span");
    tone.className = "post-sl-cooldown-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Post-SL";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "post-sl-cooldown-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "post-sl-cooldown-glance-link";
    link.href = deskAccountHref("/desk#pretrade-h");
    link.textContent = "Pre-trade →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "After SL, ≥4h buy block beside charts — anti revenge refill. Soft WARN only.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderLoopCadenceGlance(payload) {
    // Charts HTML already speaks loop cadence on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.loop-cadence-glance")) return;
    var glance = payload && payload.loop_cadence_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "loop-cadence-glance";
    wrap.setAttribute("aria-labelledby", "charts-loop-cadence-h");
    var h = document.createElement("h2");
    h.id = "charts-loop-cadence-h";
    h.className = "visually-hidden";
    h.textContent = "Loop cadence";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "loop-cadence-glance-line";
    var tone = document.createElement("span");
    tone.className = "loop-cadence-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Cadence";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "loop-cadence-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "loop-cadence-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-scan-trade");
    link.textContent = "Ops cadence →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Scan vs trade sleep beside charts — floors ≥15m / ≥5m. Packaging ≠ edge. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderImproveTickGlance(payload) {
    // Charts HTML already speaks improve tick on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.improve-tick-glance")) return;
    var glance = payload && payload.improve_tick_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "improve-tick-glance";
    wrap.setAttribute("aria-labelledby", "charts-improve-tick-h");
    var h = document.createElement("h2");
    h.id = "charts-improve-tick-h";
    h.className = "visually-hidden";
    h.textContent = "Improve tick";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "improve-tick-glance-line";
    var tone = document.createElement("span");
    tone.className = "improve-tick-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Improve";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "improve-tick-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "improve-tick-glance-link";
    link.href = deskAccountHref("/desk/ops#logs-h");
    link.textContent = "Ops logs →";
    line.appendChild(link);
    wrap.appendChild(line);
    // Desk fold owns status/age vs scan lean — the 96-char Improve line clips it.
    var lean = typeof glance.lean === "string" ? glance.lean : "";
    if (lean) {
      var leanWarn = glance.lean_warn === true;
      var leanOpen = glance.lean_open === true || leanWarn;
      var details = document.createElement("details");
      details.className = "improve-tick-lean" + (leanWarn ? " warn" : "");
      if (leanOpen) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("improve lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof glance.lean_meta === "string" && glance.lean_meta
          ? glance.lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "improve-tick-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = lean;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Last Cursor improve tick beside charts — hourly keep-alive honesty. Clipped status/age vs scan lean sits under improve lean. Failed rc warns. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderFeeAllowanceGlance(payload) {
    // Charts HTML already speaks fee allowance on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.fee-allowance-glance")) return;
    var glance = payload && payload.fee_allowance_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "fee-allowance-glance";
    wrap.setAttribute("aria-labelledby", "charts-fee-allowance-h");
    var h = document.createElement("h2");
    h.id = "charts-fee-allowance-h";
    h.className = "visually-hidden";
    h.textContent = "Fee allowance";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "fee-allowance-glance-line";
    var tone = document.createElement("span");
    tone.className = "fee-allowance-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Free legs";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "fee-allowance-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "fee-allowance-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-fee-preset");
    link.textContent = "Ops fees →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Free monthly legs beside charts — Revolut-like quota before paid fills. Crypto fees not modeled. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderFeeBurnGlance(payload) {
    // Charts HTML already speaks fee burn on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.fee-burn-glance")) return;
    var glance = payload && payload.fee_burn_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "fee-burn-glance";
    wrap.setAttribute("aria-labelledby", "charts-fee-burn-h");
    var h = document.createElement("h2");
    h.id = "charts-fee-burn-h";
    h.className = "visually-hidden";
    h.textContent = "Fee burn";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "fee-burn-glance-line";
    var tone = document.createElement("span");
    tone.className = "fee-burn-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Fees";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "fee-burn-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "fee-burn-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-fee-preset");
    link.textContent = "Ops fees →";
    line.appendChild(link);
    wrap.appendChild(line);
    var cascade = glance.realized_cascade ? String(glance.realized_cascade) : "";
    if (cascade) {
      var cascadeWarn = !!glance.realized_cascade_warn;
      var details = document.createElement("details");
      details.className =
        "fee-burn-realized-lean" + (cascadeWarn ? " warn" : "");
      if (cascadeWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("realized lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = cascadeWarn ? "warn" : "clipped";
      summary.appendChild(meta);
      details.appendChild(summary);
      var cascadeBody = document.createElement("p");
      cascadeBody.className =
        "fee-burn-realized-lean-body" + (cascadeWarn ? " warn" : "");
      cascadeBody.textContent = cascade;
      details.appendChild(cascadeBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Fee drag vs start and realized P&L beside charts — high (≥2% or fees>P&L) before chasing adds. Clipped unreadable-vs-readable lean sits under realized lean. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderStuckCapitalGlance(payload) {
    // Charts HTML already speaks Stuck capital on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.stuck-capital-glance")) return;
    var glance = payload && payload.stuck_capital_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "stuck-capital-glance";
    wrap.setAttribute("aria-labelledby", "charts-stuck-h");
    var h = document.createElement("h2");
    h.id = "charts-stuck-h";
    h.className = "visually-hidden";
    h.textContent = "Stuck capital";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "stuck-capital-glance-line";
    var tone = document.createElement("span");
    tone.className = "stuck-capital-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Stuck";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "stuck-capital-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "stuck-capital-glance-link";
    link.href = deskAccountHref("/desk/book");
    link.textContent = "Book →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Past min-hold underwater beside charts — capital trapped until TP/SL/trim. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderMinHoldLockGlance(payload) {
    // Charts HTML already speaks Hold lock on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.min-hold-lock-glance")) return;
    var glance = payload && payload.min_hold_lock_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "min-hold-lock-glance";
    wrap.setAttribute("aria-labelledby", "charts-min-hold-lock-h");
    var h = document.createElement("h2");
    h.id = "charts-min-hold-lock-h";
    h.className = "visually-hidden";
    h.textContent = "Min-hold lock";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "min-hold-lock-glance-line";
    var tone = document.createElement("span");
    tone.className = "min-hold-lock-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Hold lock";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "min-hold-lock-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "min-hold-lock-glance-link";
    link.href = deskAccountHref("/desk/ops#ops-min-hold");
    link.textContent = "Ops hold →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Lots still inside min-hold beside charts — cannot rotate/trim yet. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderPostmortemGlance(payload) {
    // Charts HTML already speaks Last exit on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.postmortem-glance")) return;
    var glance = payload && payload.postmortem_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "postmortem-glance";
    wrap.setAttribute("aria-labelledby", "charts-post-h");
    var h = document.createElement("h2");
    h.id = "charts-post-h";
    h.className = "visually-hidden";
    h.textContent = "Last closed round";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "postmortem-glance-line";
    var tone = document.createElement("span");
    tone.className = "postmortem-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Exit";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "postmortem-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "postmortem-glance-link";
    link.href = deskAccountHref("/desk/book#post-h");
    link.textContent = "Book rounds →";
    line.appendChild(link);
    wrap.appendChild(line);
    // Desk fold owns unmatched vs matched lean — the 96-char Exit line clips it.
    var lean = typeof glance.lean === "string" ? glance.lean : "";
    if (lean) {
      var leanWarn = glance.lean_warn === true;
      var details = document.createElement("details");
      details.className =
        "postmortem-unmatched-lean" + (leanWarn ? " warn" : "");
      if (leanWarn) details.open = true;
      var summary = document.createElement("summary");
      summary.appendChild(document.createTextNode("exit lean "));
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent =
        typeof glance.lean_meta === "string" && glance.lean_meta
          ? glance.lean_meta
          : "quiet";
      summary.appendChild(meta);
      details.appendChild(summary);
      var leanBody = document.createElement("p");
      leanBody.className =
        "postmortem-unmatched-lean-body" + (leanWarn ? " warn" : "");
      leanBody.textContent = lean;
      details.appendChild(leanBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Newest FIFO exit beside charts — thesis on Book. Ledger sold date is UTC; NY names the Window A session when those clocks differ. Clipped unmatched vs matched lean sits under exit lean. No MAE/MFE. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderBookLearnGlance(payload) {
    // Charts HTML already speaks Book learning on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.book-learn-glance")) return;
    var glance = payload && payload.book_learn_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "book-learn-glance";
    wrap.setAttribute("aria-labelledby", "charts-learn-h");
    var h = document.createElement("h2");
    h.id = "charts-learn-h";
    h.className = "visually-hidden";
    h.textContent = "Book learning";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "book-learn-glance-line";
    var tone = document.createElement("span");
    tone.className = "book-learn-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Learn";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "book-learn-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "book-learn-glance-link";
    link.href = deskAccountHref("/desk/book#post-h");
    link.textContent = "Book rounds →";
    line.appendChild(link);
    wrap.appendChild(line);
    var lessons = typeof glance.lessons === "string" ? glance.lessons : "";
    if (lessons) {
      var warn = glance.tone === "warn";
      var details = document.createElement("details");
      details.className = "book-learn-lessons" + (warn ? " warn" : "");
      if (warn) details.open = true;
      var summary = document.createElement("summary");
      summary.textContent = "learn notes";
      details.appendChild(summary);
      var lessonBody = document.createElement("p");
      lessonBody.className = "book-learn-lessons-body" + (warn ? " warn" : "");
      lessonBody.textContent = lessons;
      details.appendChild(lessonBody);
      wrap.appendChild(details);
    }
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Measured leftover after fees beside charts — Window A net and tagged stops. A listed-fund YTD print is not this paper window. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }


  function renderNextBuyGlance(payload) {
    // Charts HTML already speaks Next buy on first paint.
    // A later D3 fetch cannot stamp a second glance beside that snapshot.
    if (document.querySelector("section.next-buy-glance")) return;
    var glance = payload && payload.next_buy_glance;
    if (!glance || !glance.ready || !glance.line) return;
    var wrap = document.createElement("section");
    wrap.className = "next-buy-glance";
    wrap.setAttribute("aria-labelledby", "charts-size-h");
    var h = document.createElement("h2");
    h.id = "charts-size-h";
    h.className = "visually-hidden";
    h.textContent = "Next buy size";
    wrap.appendChild(h);
    var line = document.createElement("p");
    line.className = "next-buy-glance-line";
    var tone = document.createElement("span");
    tone.className = "next-buy-glance-tone " + (glance.tone || "flat");
    tone.textContent = "Size";
    line.appendChild(tone);
    var sep1 = document.createElement("span");
    sep1.className = "pretrade-sep";
    sep1.setAttribute("aria-hidden", "true");
    sep1.textContent = "·";
    line.appendChild(sep1);
    var body = document.createElement("span");
    body.className = "next-buy-glance-body";
    body.textContent = String(glance.line);
    line.appendChild(body);
    var sep2 = document.createElement("span");
    sep2.className = "pretrade-sep";
    sep2.setAttribute("aria-hidden", "true");
    sep2.textContent = "·";
    line.appendChild(sep2);
    var link = document.createElement("a");
    link.className = "next-buy-glance-link";
    link.href = deskAccountHref("/desk");
    link.textContent = "Overview size →";
    line.appendChild(link);
    wrap.appendChild(line);
    var sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent =
      "Suggested next-buy € beside charts — Overview keeps the full size block. Not a gate.";
    wrap.appendChild(sub);
    appendGlance(wrap);
  }

  function renderChartsPage(payload) {
    root.innerHTML = "";
    glanceMount = null;
    renderLiveRrGlance(payload);
    renderScanFreshness(payload);
    renderScanCoverage(payload);
    renderScreenerCountsGlance(payload);
    renderPretradeGlance(payload);
    renderNextBuyGlance(payload);
    renderSoftAllowGlance(payload);
    renderEntryGatesGlance(payload);
    renderCalmStreakGlance(payload);
    renderPromoteAbGlance(payload);
    renderBookPostureGlance(payload);
    renderBookRiskGlance(payload);
    renderMarkCoverageGlance(payload);
    renderPriceBarsGlance(payload);
    renderLedgerHealthGlance(payload);

    /* MonsterDeveloper + xang1234: collapse long policy wall (parity with HTML screens). */
    var details = document.createElement("details");
    var policyWarn = !!(payload && payload.policy_honesty_warn);
    details.className = "policy-honesty" + (policyWarn ? " warn" : "");
    details.id = "policy-honesty";
    if (policyWarn) details.open = true;
    var summary = document.createElement("summary");
    summary.appendChild(document.createTextNode("Policy honesty "));
    var meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent =
      (payload && payload.policy_honesty_meta) ||
      "crypto · exits · AI · gates · fees";
    summary.appendChild(meta);
    details.appendChild(summary);
    var intro = document.createElement("p");
    intro.className = "sub";
    intro.textContent =
      "Display-only rules. Not new entry gates. Ops keeps the toggles.";
    details.appendChild(intro);
    root.appendChild(details);
    glanceMount = details;

    renderCryptoPolicyGlance(payload);
    renderExitPolicyGlance(payload);
    renderEarningsBlackoutGlance(payload);
    renderAiModeGlance(payload);
    renderAiRolesGlance(payload);
    renderLayaGlance(payload);
    renderAiDebateGlance(payload);
    renderAiValidateScopeGlance(payload);
    renderSessionGlance(payload);
    renderEquityHoursGlance(payload);
    renderBreakoutGuardGlance(payload);
    renderLossRotationGlance(payload);
    renderStaleRotationGlance(payload);
    renderJunkFilterGlance(payload);
    renderUniverseDiscoveryGlance(payload);
    renderAtrDisplayGlance(payload);
    renderEntrySlotsGlance(payload);
    renderPromoteContractGlance(payload);
    renderGateRolesGlance(payload);
    renderGateParamsGlance(payload);
    renderBookLimitsGlance(payload);
    renderRebuyCooldownGlance(payload);
    renderDailyLossGlance(payload);
    renderConcentrationGlance(payload);
    renderListedFundOverlapGlance(payload);
    renderPostSlCooldownGlance(payload);
    renderLoopCadenceGlance(payload);
    renderImproveTickGlance(payload);
    renderFeeAllowanceGlance(payload);
    renderFeeBurnGlance(payload);
    renderStuckCapitalGlance(payload);
    renderMinHoldLockGlance(payload);
    renderPostmortemGlance(payload);
    renderBookLearnGlance(payload);

    glanceMount = null;
    renderBreadthGlance(payload);
    drawEquity(
      section(
        "Book equity path",
        "ch-eq",
        "Hover the path to read equity at each fill (cash + invested cost basis). The now tip marks open lots at the latest scan last."
      ),
      payload.equity
    );
    drawUnrealized(
      section(
        "Unrealized P&L",
        "ch-unreal",
        "Open-book mark minus cost basis over time (€ and % under the chart + tip). The now tip marks open lots at the latest scan last. No forecast."
      ),
      payload.unrealized || [],
      // Prefer server bit (never invent €0 / ±0% from bool rows in the browser).
      payload.unrealized_now_bit || ""
    );
    drawAllocation(
      section("Allocation", "ch-alloc"),
      payload.allocation,
      // Prefer server bit (never invent €0 from bool rows in the browser).
      payload.allocation_open_pnl_bit || ""
    );
    drawPrices(
      section(
        "Since your buy (avg cost = 100)",
        "ch-buy",
        "Open lots only — daily closes from entry vs avg cost. Dates on the axis + range below. No forecast."
      ),
      payload.from_buy || []
    );
    drawPrices(
      section(
        "Relative prices (~3 months, window start = 100)",
        "ch-px",
        "Holdings first, then the full scan breakout / crypto / listed funds sleeves. Daily closes stay the path. The now tip marks the latest scan last. Same calendar window (not your fill). Dates on the axis + range below."
      ),
      payload.prices
    );
  }

  function drawUnrealSpark(series) {
    var el = document.getElementById("unreal-spark");
    if (!el || !series || series.length < 2) {
      if (el) el.classList.add("is-empty");
      return;
    }
    var data = series
      .map(function (d) {
        return { t: new Date(d.t), v: coerceEuro(d.unrealized) };
      })
      .filter(function (d) {
        return d.v != null;
      });
    // Cost-shadow-only path → empty spark (never invent calm +€0.00 line).
    if (data.length < 2) {
      el.classList.add("is-empty");
      el.innerHTML = "";
      return;
    }
    el.classList.remove("is-empty");
    el.innerHTML = "";
    var last = data[data.length - 1];
    el.title =
      "Unrealized " + euroLabel(last.v) + " · path since first fill";
    var width = Math.max(el.clientWidth || 160, 120);
    var height = 36;
    var x = d3
      .scaleTime()
      .domain(d3.extent(data, function (d) { return d.t; }))
      .range([2, width - 2]);
    var ext = d3.extent(data, function (d) { return d.v; });
    var y = d3
      .scaleLinear()
      .domain([Math.min(ext[0], 0), Math.max(ext[1], 0)])
      .nice()
      .range([height - 3, 3]);
    var stroke = last.v >= 0 ? cssVar("--up", "#7dcea0") : cssVar("--down", "#e07a5f");
    var svg = d3
      .select(el)
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("aria-hidden", "true");
    if (y.domain()[0] <= 0 && y.domain()[1] >= 0) {
      svg
        .append("line")
        .attr("x1", 0)
        .attr("x2", width)
        .attr("y1", y(0))
        .attr("y2", y(0))
        .attr("stroke", "rgba(232,239,230,0.25)")
        .attr("stroke-dasharray", "2 2");
    }
    svg
      .append("path")
      .datum(data)
      .attr("fill", "none")
      .attr("stroke", stroke)
      .attr("stroke-width", 1.6)
      .attr(
        "d",
        d3
          .line()
          .x(function (d) { return x(d.t); })
          .y(function (d) { return y(d.v); })
          .curve(d3.curveMonotoneX)
      );
  }

  function loadCharts(onOk, onErr) {
    fetch(deskAccountHref("/desk/api/charts"), { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("charts HTTP " + r.status);
        return r.json();
      })
      .then(onOk)
      .catch(onErr || function () {});
  }

  var screen = document.body && document.body.getAttribute("data-screen");
  if (screen === "charts" && root) {
    loadCharts(renderChartsPage, function () {
      showError("Could not load chart data.");
    });
  } else if (screen === "book" && typeof d3 !== "undefined") {
    loadCharts(function (payload) {
      drawSparks(payload.from_buy || []);
    });
  } else if (screen === "overview" && typeof d3 !== "undefined") {
    loadCharts(function (payload) {
      drawUnrealSpark(payload.unrealized || []);
    });
  }
})();
