/* 「대구 89, 핀 꽂기」 동 선택 · 핀 상세 · 상태(로딩/오류/빈 결과) 처리.
   JS가 없거나 실패해도 서버가 그린 내용(SSR)과 동별 고정 페이지(/dong/<동>)는 그대로 쓸 수 있다. */
(function () {
  "use strict";
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  function readJSON(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (e) { return null; }
  }

  var boot = readJSON("bootstrap") || {};
  var svg = document.getElementById("map");
  var proj = boot.proj || null;
  var currentMembers = null;
  var currentName = boot.defaultDong || null;
  var onDongPage = !!boot.onDongPage;
  var extraOn = false;
  var lastRequested = null;
  var lastView = boot.view || null;
  var LAST_DONG_KEY = "daeguPinsLastDong";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }
  function catKey(url) {
    if (!url || url.indexOf("/c/") < 0) return "";
    return url.split("/c/")[url.split("/c/").length - 1].split("/r/")[0].replace(/^\/+|\/+$/g, "");
  }
  function fmtDist(m) {
    if (m === 0) return "이 동 안";
    return "약 " + (m / 1000).toFixed(1) + "km · " + (m === 0 ? 0 : Math.max(1, Math.round(m * 1.3 / 80))) + "분";
  }
  function fmtWalk(m, walk) {
    if (m === 0) return "이 동 안";
    return "약 " + (m / 1000).toFixed(1) + "km · 도보 " + walk + "분";
  }
  function xy(lat, lng) {
    if (!proj) return [0, 0];
    var x = proj.offX + (lng - proj.minLng) * proj.kx * proj.scale;
    var y = proj.offY + (proj.maxLat - lat) * proj.scale;
    return [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
  }

  /* ---------------- 상태 표시 ---------------- */
  var statusBox = document.getElementById("status");
  var loadingEl = document.getElementById("status-loading");
  var errorEl = document.getElementById("status-error");
  var errorLink = document.getElementById("error-dong-link");

  function showLoading(name) {
    if (!statusBox) return;
    statusBox.hidden = false;
    if (loadingEl) { loadingEl.hidden = false; loadingEl.textContent = (name || "동") + "의 핀을 옮기는 중…"; }
    if (errorEl) errorEl.hidden = true;
  }
  function showError(name) {
    if (!statusBox) return;
    statusBox.hidden = false;
    if (loadingEl) loadingEl.hidden = true;
    if (errorEl) errorEl.hidden = false;
    if (errorLink && name) errorLink.href = "/dong/" + encodeURIComponent(name);
  }
  function clearStatus() {
    if (!statusBox) return;
    if (loadingEl) loadingEl.hidden = true;
    if (errorEl) errorEl.hidden = true;
    statusBox.hidden = true;
  }

  /* ---------------- 핀 상세 ---------------- */
  var pd = document.getElementById("pin-detail");
  function showPinDetail(d) {
    if (!pd) return;
    $("#pd-kicker").textContent = (d.rank ? d.rank + "위 · " : "") + d.category;
    $("#pd-name").textContent = d.name;
    var meta = [];
    if (d.score != null) meta.push("점수 " + d.score);
    if (d.district || d.dong) meta.push((d.district || "") + " " + (d.dong || ""));
    if (d.address) meta.push(d.address);
    $("#pd-meta").textContent = meta.join(" · ");
    var links = [];
    if (d.entity_url) links.push('<a class="deeplink" href="' + esc(d.entity_url) + '" target="_blank" rel="noopener">GenRank 업체 원문</a>');
    if (d.category_url) links.push('<a class="deeplink" href="' + esc(d.category_url) + '" target="_blank" rel="noopener">업종 순위 원문</a>');
    $("#pd-links").innerHTML = links.join(" &nbsp; ");
    pd.hidden = false;
  }
  function pinDataFromEl(g) {
    var ds = g.dataset || {};
    if (ds.pinIndex != null && boot.view && boot.view.pins) {
      var p = boot.view.pins[Number(ds.pinIndex)];
      if (p) return p;
    }
    return {
      rank: ds.rank, category: ds.category, name: ds.name, score: ds.score,
      dong: ds.dong, district: ds.district, address: ds.address,
      entity_url: ds.entityUrl, category_url: ds.categoryUrl
    };
  }
  function bindPinClicks() {
    if (!svg) return;
    svg.addEventListener("click", function (ev) {
      var g = ev.target.closest ? ev.target.closest(".pin") : null;
      if (!g || g.classList.contains("is-dim")) return;
      showPinDetail(pinDataFromEl(g));
    });
    svg.addEventListener("keydown", function (ev) {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      var g = ev.target.closest ? ev.target.closest(".pin") : null;
      if (!g) return;
      ev.preventDefault();
      showPinDetail(pinDataFromEl(g));
    });
  }

  /* ---------------- 동 선택 ---------------- */
  function dongMark(name, view) {
    var layer = document.getElementById("dong-layer");
    if (!layer || !proj || !view) return;
    while (layer.firstChild) layer.removeChild(layer.firstChild);
    var lat = view.lat, lng = view.lng;
    if ((lat == null || lng == null) && boot.dongIndex) {
      if (boot.dongIndex[name]) { lat = boot.dongIndex[name].lat; lng = boot.dongIndex[name].lng; }
      else if (view.members && view.members.length && boot.dongIndex[view.members[0]]) {
        lat = boot.dongIndex[view.members[0]].lat; lng = boot.dongIndex[view.members[0]].lng;
      }
    }
    if (lat == null || lng == null) return;
    var p = xy(lat, lng);
    var NS = "http://www.w3.org/2000/svg";
    var c = document.createElementNS(NS, "circle");
    c.setAttribute("class", "dong-mark");
    c.setAttribute("cx", p[0]); c.setAttribute("cy", p[1]); c.setAttribute("r", "26");
    layer.appendChild(c);
    var t = document.createElementNS(NS, "text");
    t.setAttribute("class", "dong-mark-label");
    t.setAttribute("x", p[0]); t.setAttribute("y", (p[1] - 68));
    t.textContent = view.name || name;
    layer.appendChild(t);
  }

  function applyFilter(members) {
    currentMembers = members ? members.slice() : null;
    var set = {};
    (members || []).forEach(function (m) { set[m] = true; });
    var filtering = !!members;
    $$(".pin", svg).forEach(function (g) {
      if (g.closest("#extra-layer")) return; // 2~3위는 따로 처리
      var on = !filtering || set[g.dataset.dong];
      g.classList.toggle("is-dim", !on);
      g.classList.toggle("is-hit", filtering && on);
    });
    $$("#extra-layer .pin", svg).forEach(function (g) {
      var on = !filtering || set[g.dataset.dong];
      g.classList.toggle("is-dim", !on);
      g.classList.toggle("is-hit", filtering && on);
    });
  }

  function renderPanel(v) {
    var title = document.getElementById("dp-title");
    if (title) title.textContent = (v.district ? v.district + " " : "") + v.name + "에서 AI가 부른 1위";
    var sub = document.getElementById("dp-sub");
    if (sub) {
      var st = (v.nearest_stations || []).map(function (s) {
        return s.name + "역(" + s.line + "호선) 약 " + (s.distance_m / 1000).toFixed(1) + "km";
      }).join(" · ");
      sub.innerHTML = (st ? "가까운 역: " + esc(st) + " · " : "") + '<a href="/dong/' + encodeURIComponent(v.name) + '">이 동 고정 페이지 →</a>';
    }
    var cnt = document.getElementById("dp-count");
    if (cnt) cnt.textContent = v.top1_count + "곳";
    var pv = document.querySelector(".dp-preview");
    if (pv) pv.textContent = "선택한 동네 · " + v.name + " 기준입니다";
    var rl = document.getElementById("remind-link");
    if (rl) rl.href = "/dong/" + encodeURIComponent(v.name) + "/remind.ics";
    var pins = document.getElementById("dp-pins");
    if (pins) {
      if (!v.top1_names || !v.top1_names.length) {
        pins.innerHTML = '<li class="pl-empty">이 동에는 위치를 확인한 AI 1위가 없습니다. 아래 ‘가까운 1위’에서 가장 가까운 곳을 보여 드립니다.</li>';
      } else {
        pins.innerHTML = v.top1_names.map(function (n) {
          var ck = catKey(n.category_url);
          var cat = ck ? '<a href="/c/' + esc(ck) + '">' + esc(n.category) + '</a>' : esc(n.category);
          return '<li><span class="pl-cat">' + cat + '</span>' +
            '<a class="pl-name" href="' + esc(n.entity_url) + '" target="_blank" rel="noopener">' + esc(n.name) + '</a>' +
            '<span class="pl-score">' + Number(n.score).toFixed(1) + '</span>' +
            '<a class="deeplink" href="' + esc(n.category_url) + '" target="_blank" rel="noopener">업종 순위 원문</a></li>';
        }).join("");
      }
    }
    var near = document.getElementById("dp-near");
    if (near) {
      var tb = near.querySelector("tbody");
      if (tb) {
        tb.innerHTML = (v.nearest5 || []).map(function (n) {
          return "<tr><td>" + esc(n.category) + "</td>" +
            '<td><a href="' + esc(n.entity_url) + '" target="_blank" rel="noopener">' + esc(n.name) + "</a></td>" +
            "<td>" + esc(n.dong) + (n.from_here ? ' <span class="tag-here">이 동</span>' : "") + "</td>" +
            "<td>" + (n.distance_m === 0 ? "이 동 안" : "약 " + (n.distance_m / 1000).toFixed(1) + "km · " + n.walk_min + "분") + "</td>" +
            '<td><a class="deeplink" href="' + esc(n.category_url) + '" target="_blank" rel="noopener">원문</a></td></tr>';
        }).join("");
      }
    }
    var watch = document.getElementById("dp-watch");
    if (watch) {
      watch.innerHTML = (v.watch5 || []).map(function (n) {
        var wk = catKey(n.category_url);
        var wcat = wk ? '<a href="/c/' + esc(wk) + '">' + esc(n.category) + '</a>' : esc(n.category);
        return '<li><span class="wl-cat">' + wcat + '</span>' +
          '<a class="wl-name" href="' + esc(n.entity_url) + '" target="_blank" rel="noopener">' + esc(n.name) + "</a>" +
          '<span class="wl-dist">' + (n.distance_m === 0 ? "이 동 안" : esc(n.dong) + " · 약 " + (n.distance_m / 1000).toFixed(1) + "km · 도보 " + n.walk_min + "분") + "</span>" +
          '<a class="deeplink" href="' + esc(n.category_url) + '" target="_blank" rel="noopener">원문</a></li>';
      }).join("");
    }
  }

  function applyView(v) {
    currentName = v.name;
    lastView = v;
    // 동을 바꾸면 이전에 열어 둔 다른 동 핀의 상세 카드는 닫는다
    if (pd) pd.hidden = true;
    try { document.title = v.name + "에서 AI가 부른 1위: " + v.top1_count + "곳 | 대구 89, 핀 꽂기"; } catch (e) {}
    var stamp = document.getElementById("stamp");
    var sc = document.getElementById("stamp-count");
    var sd = document.getElementById("stamp-dong");
    if (sc) sc.textContent = v.top1_count;
    if (sd) sd.textContent = v.name;
    if (stamp) {
      stamp.classList.remove("is-hit", "is-total");
      // reflow 후 애니메이션 재생
      void stamp.offsetWidth;
      stamp.classList.add("is-hit");
    }
    var small = document.getElementById("stamp-small");
    if (small) small.textContent = "이 동에서 AI가 부른 1위";
    applyFilter(v.members);
    dongMark(v.name, v);
    renderPanel(v);
    $$("#dong-chips [data-dong]").forEach(function (el) {
      var on = el.dataset.dong === v.name;
      el.classList.toggle("chip-on", on);
      if (el.tagName === "BUTTON") el.setAttribute("aria-pressed", on ? "true" : "false");
      else if (on) el.setAttribute("aria-current", "true");
      else el.removeAttribute("aria-current");
    });
  }

  /* ---------------- 결과 복사 · 최근 본 동네 · 캘린더 알림 ---------------- */
  function summaryText(v) {
    if (!v) return "";
    var week = boot.week ? " " + boot.week : "";
    var lines = ["대구 89, 핀 꽂기 \u2014 " + (v.district ? v.district + " " : "") + v.name +
      "에서 AI가 부른 1위: " + v.top1_count + "곳 (GenRank 지역 지수" + week + ")"];
    (v.top1_names || []).forEach(function (n) {
      lines.push("- " + n.category + ": " + n.name + " (" + Number(n.score).toFixed(1) + ")");
    });
    if (v.top1_count === 0) lines.push("- 이 동에는 위치를 확인한 AI 1위가 없습니다. 아래는 가장 가까운 1위입니다.");
    (v.nearest5 || []).slice(0, 3).forEach(function (n) {
      lines.push("가까운 1위: " + n.category + " " + n.name + " · " +
        (n.distance_m === 0 ? "이 동 안" : "약 " + (n.distance_m / 1000).toFixed(1) + "km · 도보 " + n.walk_min + "분"));
    });
    lines.push("출처: GenRank.com · " + location.origin + (v.group_url || ""));
    return lines.join("\n");
  }
  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }
  function bindCopy() {
    var btn = document.getElementById("copy-summary");
    var done = document.getElementById("copy-done");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var text = summaryText(lastView);
      function finish(ok) {
        if (!done) return;
        done.hidden = false;
        done.textContent = ok ? "복사했습니다" : "복사하지 못했습니다. 화면의 글을 길게 눌러 복사해 주세요";
        setTimeout(function () { done.hidden = true; }, 2400);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { finish(true); }, function () { finish(fallbackCopy(text)); });
      } else {
        finish(fallbackCopy(text));
      }
    });
  }
  function bindRecentDong() {
    var chips = document.getElementById("dong-chips");
    if (!chips || onDongPage) return;
    var name = null;
    try { name = localStorage.getItem(LAST_DONG_KEY); } catch (e) { name = null; }
    if (!name || chips.querySelector('[data-dong="' + name.replace(/"/g, "") + '"]')) return;
    var a = document.createElement("a");
    a.className = "chip chip-recent";
    a.id = "recent-dong";
    a.href = "/dong/" + encodeURIComponent(name);
    a.dataset.dong = name;
    a.textContent = "지난번 본 동 · " + name;
    chips.insertBefore(a, chips.firstChild);
  }
  function rememberDong(name) {
    try { localStorage.setItem(LAST_DONG_KEY, name); } catch (e) {}
  }

  function selectDong(name, push) {
    if (!name) return;
    lastRequested = name;
    showLoading(name);
    // 체감 속도를 위해 한 프레임 뒤에 요청 (로딩 상태가 먼저 보이도록)
    requestAnimationFrame(function () {
      fetch("/api/dong/" + encodeURIComponent(name) + ".json", { headers: { "Accept": "application/json" } })
        .then(function (r) { if (!r.ok && r.status !== 200) throw new Error("HTTP " + r.status); return r.json(); })
        .then(function (v) {
          if (!v || v.ok === false) throw new Error((v && v.message) || "bad payload");
          applyView(v);
          clearStatus();
          rememberDong(v.name);
          if (push && history.pushState) history.pushState({ dong: v.name }, "", "/dong/" + encodeURIComponent(v.name));
        })
        .catch(function () {
          showError(name);
        });
    });
  }

  function bindDongPickers() {
    document.addEventListener("click", function (ev) {
      var el = ev.target.closest ? ev.target.closest("[data-dong]") : null;
      if (!el || !svg || onDongPage) return;
      if (el.closest("#dong-panel") || el.classList.contains("pin")) return;
      var name = el.dataset.dong;
      if (!name) return;
      ev.preventDefault();
      selectDong(name, true);
    });
  }

  function bindExtraToggle() {
    var btn = document.getElementById("toggle-extra");
    var layer = document.getElementById("extra-layer");
    if (!btn || !layer) return;
    btn.addEventListener("click", function () {
      extraOn = !extraOn;
      // SVG <g>는 hidden IDL 속성이 없으므로 속성으로 직접 켜고 끈다.
      if (extraOn) layer.removeAttribute("hidden"); else layer.setAttribute("hidden", "");
      btn.setAttribute("aria-pressed", extraOn ? "true" : "false");
      btn.textContent = extraOn ? "1~3위 핀 접기" : "1~3위까지 펼치기";
      applyFilter(currentMembers);
    });
  }

  function bindRetry() {
    var btn = document.getElementById("retry-btn");
    if (!btn) return;
    btn.addEventListener("click", function () { selectDong(lastRequested || currentName, false); });
  }

  function bindPopState() {
    window.addEventListener("popstate", function () {
      var m = location.pathname.match(/^\/dong\/(.+)$/);
      if (m && svg && !onDongPage) {
        selectDong(decodeURIComponent(m[1]), false);
      }
    });
  }

  function init() {
    bindPinClicks();
    bindExtraToggle();
    bindRetry();
    bindCopy();
    bindRecentDong();
    if (!onDongPage && svg) {
      bindDongPickers();
      bindPopState();
      // 첫 화면은 필터 없이 모든 1위 핀을 보여 준다 (핀이 툭툭 꽂히는 장면).
      // 아래 ‘내 동네 미리보기’ 패널만 기본 동(두산동)으로 채워 둔다.
      applyFilter(null);
      currentName = null;
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
