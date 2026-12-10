/*! paper desk — countdown + a11y helpers (no deps) */
(function () {
  "use strict";

  var skip = document.querySelector("a.skip");
  if (skip) {
    skip.addEventListener("click", function () {
      var main = document.getElementById("main");
      if (main) {
        window.setTimeout(function () {
          main.focus();
        }, 0);
      }
    });
  }

  var form = document.querySelector("[data-ops-config]");
  if (form) {
    var status = document.getElementById("ops-config-status");
    var saveBtn = form.querySelector(".ops-save");

    function setStatus(text, kind) {
      if (!status) {
        return;
      }
      status.textContent = text || "";
      status.classList.remove("is-ok", "is-err");
      if (kind) {
        status.classList.add(kind);
      }
    }

    function readConfigBody() {
      var modeEl = document.getElementById("ops-ai-mode");
      var modelEl = document.getElementById("ops-ai-model");
      var multiEl = document.getElementById("ops-multi-role");
      var regimeEl = document.getElementById("ops-regime");
      var rsEl = document.getElementById("ops-rs");
      var breadthEl = document.getElementById("ops-breadth");
      var promoteEl = document.getElementById("ops-promote");
      var feeEl = document.getElementById("ops-fee-preset");
      var maxEl = document.getElementById("ops-max-pos");
      var holdEl = document.getElementById("ops-min-hold");
      return {
        ai_mode: modeEl ? modeEl.value : "off",
        ai_model: modelEl ? String(modelEl.value || "").trim() : "",
        ai_multi_role: multiEl ? !!multiEl.checked : true,
        regime_gate: regimeEl ? !!regimeEl.checked : true,
        rs_gate: rsEl ? !!rsEl.checked : true,
        breadth_gate: breadthEl ? !!breadthEl.checked : true,
        promote_experiment_strategy: promoteEl ? !!promoteEl.checked : false,
        fee_preset: feeEl ? feeEl.value : "revolut_standard",
        max_positions: maxEl ? parseInt(maxEl.value, 10) : 5,
        min_hold_hours: holdEl ? parseFloat(holdEl.value) : 24,
      };
    }

    function parseJsonResponse(res) {
      // xang1234 #621: a non-JSON 502/503 body is still an HTTP failure —
      // do not fall through to the network catch as if the backend were down.
      return res
        .json()
        .then(function (data) {
          return { ok: res.ok, status: res.status, data: data };
        })
        .catch(function () {
          return {
            ok: res.ok,
            status: res.status,
            data: { detail: "Save failed (" + res.status + ")" },
          };
        });
    }

    // FinRobot task-ownership: keep Mode A ?account= on Save/dry-run so audit
    // viewing matches the open Ops surface (mutation scope stays shared root).
    function opsConfigUrl(extraQuery) {
      var params = new URLSearchParams(window.location.search || "");
      var account = String(params.get("account") || "").trim();
      var q = new URLSearchParams();
      if (account) {
        q.set("account", account);
      }
      if (extraQuery) {
        Object.keys(extraQuery).forEach(function (key) {
          if (extraQuery[key] != null && extraQuery[key] !== "") {
            q.set(key, String(extraQuery[key]));
          }
        });
      }
      var qs = q.toString();
      return qs ? "/desk/api/config?" + qs : "/desk/api/config";
    }

    function putConfig(body) {
      setStatus("Saving…", null);
      return fetch(opsConfigUrl(), {
        method: "PUT",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
      })
        .then(parseJsonResponse)
        .then(function (result) {
          if (!result.ok) {
            var detail =
              (result.data && (result.data.detail || result.data.note)) ||
              "Save failed (" + result.status + ")";
            setStatus(String(detail), "is-err");
            return;
          }
          // xang1234 incomplete-publish + FinRobot/portfolio AI: toast · ok
          // matches last-action accepted · ok; stamp miss speaks · thin (not
          // bare · audited, which hid hanging pending · hang on glance).
          // Server ownership bit already carries · thin on stamp miss — do
          // not append · thin again beside · agree (agree · thin clash).
          var stamp =
            result.data.audit_stamp_bit ||
            (result.data.audit_outcome === "accepted"
              ? result.data.audit_outcome_recorded === false
                ? "thin"
                : "ok"
              : "");
          // xang1234 #636: speak which knobs this Save affected (not bare AI mode).
          var impactBit =
            result.data.changed_bit
              ? " · " + String(result.data.changed_bit)
              : "";
          // FinRobot ownership: named ?account= Save still hits shared knobs.
          var ownBit =
            result.data.ops_shared_ownership_bit
              ? " · " + String(result.data.ops_shared_ownership_bit)
              : "";
          var ownHasThin = ownBit.indexOf(" · thin") >= 0;
          var auditBit = "";
          if (stamp === "ok") {
            auditBit = " · ok";
          } else if (stamp === "thin" && !ownHasThin) {
            auditBit = " · thin";
          } else if (!stamp && result.data.action_id) {
            auditBit =
              " · audit " + String(result.data.audit_outcome || "?");
          }
          setStatus(
            "Saved · AI " +
              result.data.ai_mode +
              impactBit +
              ownBit +
              auditBit +
              " · applies on next trader loop",
            stamp === "thin" ? "is-err" : "is-ok"
          );
        });
    }

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var body = readConfigBody();
      if (saveBtn) {
        saveBtn.disabled = true;
      }
      setStatus("Checking Save impact…", null);

      // xang1234 #636: dry-run first; hot book/fee/promote asks confirm before write.
      fetch(opsConfigUrl({ dry_run: "1" }), {
        method: "PUT",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
      })
        .then(parseJsonResponse)
        .then(function (preview) {
          if (!preview.ok) {
            var pdetail =
              (preview.data && (preview.data.detail || preview.data.note)) ||
              "Preview failed (" + preview.status + ")";
            setStatus(String(pdetail), "is-err");
            return;
          }
          if (preview.data && preview.data.needs_confirm) {
            var msg =
              String(preview.data.confirm || "").trim() ||
              "Save moves live paper risk. Continue?";
            if (!window.confirm(msg)) {
              setStatus("Save cancelled — hot Δ not applied", null);
              return;
            }
          }
          return putConfig(body);
        })
        .catch(function () {
          setStatus("Network error — is openbb-backend up?", "is-err");
        })
        .finally(function () {
          if (saveBtn) {
            saveBtn.disabled = false;
          }
        });
    });
  }

  var logRoot = document.querySelector("[data-ops-logs]");
  if (logRoot) {
    var sourceEl = document.getElementById("ops-log-source");
    var viewEl = document.getElementById("ops-log-view");
    var metaEl = document.getElementById("ops-log-meta");
    var es = null;
    var stickBottom = true;

    function setMeta(text) {
      if (metaEl) {
        metaEl.textContent = text || "";
      }
    }

    function appendLines(text) {
      if (!viewEl || !text) {
        return;
      }
      viewEl.textContent += text;
      if (viewEl.textContent.length > 400000) {
        viewEl.textContent = viewEl.textContent.slice(-300000);
      }
      if (stickBottom) {
        viewEl.scrollTop = viewEl.scrollHeight;
      }
    }

    if (viewEl) {
      viewEl.addEventListener("scroll", function () {
        var gap = viewEl.scrollHeight - viewEl.scrollTop - viewEl.clientHeight;
        stickBottom = gap < 48;
      });
    }

    function disconnect(reason) {
      if (es) {
        es.close();
        es = null;
      }
      if (reason) {
        setMeta(reason);
      }
    }

    // clear:false keeps the buffer when resuming after tab-idle pause
    // (xang1234 #874 — stop idle Ops SSE / UI polling).
    function connect(opts) {
      if (!sourceEl || !viewEl) {
        return;
      }
      opts = opts || {};
      var clear = opts.clear !== false;
      disconnect();
      var source = sourceEl.value || "trader";
      if (clear) {
        viewEl.textContent = "";
        stickBottom = true;
      }
      setMeta("Connecting " + source + "…");
      es = new EventSource("/desk/api/logs/" + encodeURIComponent(source) + "/stream");
      es.onopen = function () {
        setMeta(source + " · live");
      };
      es.onmessage = function (ev) {
        appendLines((ev.data || "") + "\n");
      };
      es.addEventListener("logerror", function (ev) {
        if (ev && ev.data) {
          setMeta("Error: " + ev.data);
        }
      });
      es.onerror = function () {
        if (es && es.readyState === EventSource.CLOSED) {
          setMeta(source + " · disconnected");
        } else {
          setMeta(source + " · reconnecting…");
        }
      };
    }

    if (sourceEl) {
      sourceEl.addEventListener("change", function () {
        connect({ clear: true });
      });
    }
    if (!document.hidden) {
      connect({ clear: true });
    } else {
      setMeta(
        ((sourceEl && sourceEl.value) || "trader") + " · paused · tab idle"
      );
    }
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) {
        var src = (sourceEl && sourceEl.value) || "trader";
        disconnect(src + " · paused · tab idle");
        return;
      }
      connect({ clear: false });
    });
    window.addEventListener("beforeunload", function () {
      disconnect();
    });
  }

  var el = document.getElementById("refresh-eta");
  if (!el) {
    return;
  }

  // Paper desk: marks/scans move slowly — default 5 minutes (was 60s).
  var raw = el.getAttribute("data-seconds");
  var total = parseInt(raw, 10);
  if (!isFinite(total) || total < 30 || total > 3600) {
    total = 300;
  }

  var left = total;

  function formatLeft(sec) {
    if (sec >= 60) {
      var m = Math.floor(sec / 60);
      var s = sec % 60;
      return m + "m " + (s < 10 ? "0" : "") + s + "s";
    }
    return sec + "s";
  }

  function paint() {
    // Idle tab: speak pause (xang1234 #874) — do not look like a live countdown.
    if (document.hidden) {
      el.textContent = "paused";
      el.title = "Tab idle — countdown resets when you return";
      return;
    }
    el.title = "Auto-refresh pauses while the tab is idle";
    el.textContent = formatLeft(left);
  }

  function reloadSafe() {
    // FinRobot / Mode A: keep ?account= (and the rest of the query) so a
    // 5m refresh cannot bounce a named book back to legacy root — Ops Save
    // already preserves viewing via opsConfigUrl; countdown must match.
    var path = window.location.pathname || "/desk";
    if (path.indexOf("/desk") !== 0) {
      path = "/desk";
    }
    var search = window.location.search || "";
    window.location.assign(path + search);
  }

  paint();

  // Resume after idle resets the full window so a long background stay
  // cannot fire an immediate stale reload (xang1234 #874 cut idle poll).
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      paint();
      return;
    }
    left = total;
    paint();
  });

  window.setInterval(function () {
    if (document.hidden) {
      return;
    }
    left -= 1;
    if (left <= 0) {
      reloadSafe();
      return;
    }
    paint();
  }, 1000);
})();
