(function () {
  "use strict";

  var SPEC = window.VERIFY_LOOP_SPECIMEN;
  if (!SPEC) return;
  var FRAMES = SPEC.frames;
  var BY_F = {};
  FRAMES.forEach(function (row) { BY_F[row.f] = row; });
  var SESSION_DIR = SPEC.session_dir;
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function pad(n, w) { var s = String(n); while (s.length < w) s = "0" + s; return s; }
  function fmtMs(ms) {
    var s = Math.floor(ms / 1000), r = ms % 1000;
    if (s >= 60) {
      var m = Math.floor(s / 60);
      return m + " 分 " + pad(s % 60, 2) + " 秒";
    }
    return s + " 秒 " + pad(r, 3);
  }
  function fmtPct(v) { return (v * 100).toFixed(4).replace(/0+$/, "").replace(/\.$/, "") + "%"; }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* ---------- masthead section highlight ---------- */
  var navLinks = $$(".masthead-nav a");
  var navMap = {};
  navLinks.forEach(function (a) { navMap[a.getAttribute("href").slice(1)] = a; });
  if ("IntersectionObserver" in window) {
    var sectionIO = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        var link = navMap[entry.target.id];
        if (!link) return;
        if (entry.isIntersecting) {
          navLinks.forEach(function (a) { a.classList.remove("is-active"); });
          link.classList.add("is-active");
        }
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    $$("section[id]").forEach(function (s) { sectionIO.observe(s); });
  }

  /* ---------- evidence viewer ---------- */
  var img = $("#ev-img");
  var canvas = $("#ev-canvas");
  var range = $("#ev-range");
  var ribbon = $("#ev-ribbon");
  var ticks = $("#ev-ticks");
  var evTag = $("#ev-tag");
  var fLabel = $("#ev-f");
  var tLabel = $("#ev-t");
  var inputsList = $("#ev-inputs");
  var objsStats = $("#ev-objs");
  var diffList = $("#ev-diff");
  var hotBtn = $("#ev-hot");
  var hotList = $("#ev-hotlist");
  var modeButtons = $$(".mode-btn");
  var blocks = $$(".ev-block");
  var ctx = canvas.getContext("2d");
  var overlay = "objects";
  var currentFrame = 31;
  var hotOpen = false;
  var MOMENTS = {
    1: { x: 526, y: 203 },
    2: { x: 526, y: 203 },
    20: { x: 448, y: 365 },
    31: { x: 502, y: 534 },
    32: { x: 502, y: 534 },
    55: { x: 502, y: 534 }
  };

  var EV_NAMES = {
    LV_EVENT_CLICKED: "CLICKED",
    LV_EVENT_VALUE_CHANGED: "VALUE_CHANGED",
    LV_EVENT_PRESSED: "PRESSED",
    LV_EVENT_PRESSING: "PRESSING",
    LV_EVENT_RELEASED: "RELEASED"
  };

  function frameTag(f) {
    var row = BY_F[f];
    var d = row.diff ? "有变化 " + fmtPct(row.diff.r) : "起始帧";
    return "F" + pad(f, 3) + " · " + row.inputs.length + " 条输入 · " + d;
  }

  function buildRibbon() {
    var frag = document.createDocumentFragment();
    FRAMES.forEach(function (row) {
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "option");
      b.dataset.frame = row.f;
      b.title = frameTag(row.f);
      b.setAttribute("aria-label", frameTag(row.f));
      if (row.f === 31) b.classList.add("is-evidence");
      var im = document.createElement("img");
      im.loading = "lazy";
      im.src = "../media/architecture/thumbs/" + pad(row.f, 3) + ".webp";
      im.width = 200; im.height = 150;
      im.alt = "";
      b.appendChild(im);
      frag.appendChild(b);
    });
    ribbon.appendChild(frag);
  }

  function buildTicks() {
    var end = SPEC.end_ms || 1;
    var frag = document.createDocumentFragment();
    [1, 14, 17, 21, 31, 32, 55].forEach(function (f) {
      var i = document.createElement("i");
      i.className = "hero-tick";
      i.style.left = ((BY_F[f].t / end) * 100) + "%";
      i.title = "F" + pad(f, 3) + " · " + fmtMs(BY_F[f].t);
      frag.appendChild(i);
    });
    ticks.appendChild(frag);
  }

  function draw() {
    var row = BY_F[currentFrame];
    canvas.width = 800;
    canvas.height = 600;
    ctx.clearRect(0, 0, 800, 600);
    if (overlay === "objects") {
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(227,197,140,.32)";
      row.boxes.forEach(function (b) {
        var r = b.r;
        if (r[2] < 8 || r[3] < 8) return;
        ctx.strokeRect(r[0] + .5, r[1] + .5, r[2] - 1, r[3] - 1);
      });
      var focus = MOMENTS[currentFrame];
      if (focus) {
        var f = pick(row.boxes, focus.x, focus.y);
        if (f) {
          var r = f.r;
          ctx.fillStyle = "rgba(227,197,140,.1)";
          ctx.fillRect(r[0] + .5, r[1] + .5, r[2] - 1, r[3] - 1);
          ctx.strokeStyle = "rgba(240,205,145,.98)";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(r[0] + .5, r[1] + .5, r[2] - 1, r[3] - 1);
          ctx.fillStyle = "rgba(14,12,9,.9)";
          var labelW = 6.6 * f.n.length + 12;
          var lx = Math.min(Math.max(0, r[0]), 800 - labelW);
          var ly = r[1] - 20 < 0 ? r[1] + r[3] + 2 : r[1] - 20;
          ctx.fillRect(lx, ly, labelW, 18);
          ctx.fillStyle = "rgba(240,205,145,.98)";
          ctx.font = "12px 'Cascadia Mono', Consolas, monospace";
          ctx.fillText(f.n, lx + 6, ly + 13);
        }
        ctx.beginPath();
        ctx.strokeStyle = "rgba(232,242,252,.95)";
        ctx.lineWidth = 1;
        ctx.moveTo(focus.x - 9, focus.y); ctx.lineTo(focus.x + 9, focus.y);
        ctx.moveTo(focus.x, focus.y - 9); ctx.lineTo(focus.x, focus.y + 9);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(focus.x, focus.y, 4, 0, Math.PI * 2);
        ctx.stroke();
      }
    } else if (overlay === "diff" && row.diff) {
      var b = row.diff.b;
      ctx.fillStyle = "rgba(196,106,90,.2)";
      ctx.strokeStyle = "rgba(226,146,128,.95)";
      ctx.lineWidth = 2;
      ctx.fillRect(b[0], b[1], b[2], b[3]);
      ctx.strokeRect(b[0] + 1, b[1] + 1, Math.max(1, b[2] - 2), Math.max(1, b[3] - 2));
      ctx.fillStyle = "rgba(14,12,9,.85)";
      ctx.fillRect(b[0], Math.max(0, b[1] - 20), 190, 18);
      ctx.fillStyle = "rgba(242,234,220,.96)";
      ctx.font = "12px 'Cascadia Mono', Consolas, monospace";
      ctx.fillText("bbox " + b[2] + "×" + b[3] + " · " + row.diff.px + " px", b[0] + 5, Math.max(14, b[1] - 7));
    }
  }

  function renderInputs(row) {
    var items = [];
    row.inputs.forEach(function (it) {
      var label, value;
      if (it.dev === "pointer") {
        label = "pointer " + it.act;
        value = it.x + " " + it.y + (it.hit ? " → " + it.hit : "");
      } else if (it.dev === "key") {
        label = "key " + it.act;
        value = it.key + (it.delivered === false ? " · 未送达" : " · 送达");
      } else {
        label = String(it.dev || "input");
        value = "";
      }
      items.push('<li><span class="k">' + esc(label) + '</span><span class="hit">' + esc(value) + '</span><span class="k">seq ' + it.seq + "</span></li>");
    });
    if (!items.length) items.push('<li><span class="k">无输入</span><span>本帧只由时间推进</span></li>');
    inputsList.innerHTML = items.join("");
  }

  function renderObjects(row) {
    var on = row.boxes.length;
    var named = row.named;
    objsStats.textContent = row.n + " 个对象 · " + named + " 个命名 · " + on + " 个屏内可见";
    hotList.innerHTML = row.boxes.map(function (b) {
      var ev = b.e ? (EV_NAMES[b.e] || b.e.replace(/^LV_EVENT_/, "")) : "—";
      return "<li><b>" + esc(b.n) + "</b><span>" + esc(ev) + " · " + b.r[2] + "×" + b.r[3] + "</span></li>";
    }).join("");
    hotList.classList.toggle("is-open", hotOpen);
    hotBtn.setAttribute("aria-expanded", hotOpen ? "true" : "false");
  }

  function renderDiff(row) {
    if (!row.diff) {
      diffList.innerHTML = '<div><dt>首帧</dt><dd>无上一保留帧</dd></div><div><dt>阈值</dt><dd>10 / 255</dd></div>';
      return;
    }
    var d = row.diff;
    var total = 800 * 600;
    var b = d.b;
    diffList.innerHTML = [
      '<div><dt>变化面积</dt><dd class="hot">' + fmtPct(d.r) + "</dd></div>",
      "<div><dt>变化像素</dt><dd>" + d.px + "</dd></div>",
      "<div><dt>bbox</dt><dd>" + b[0] + "," + b[1] + " " + b[2] + "×" + b[3] + "</dd></div>",
      "<div><dt>最大通道差</dt><dd>" + d.max.toFixed(3) + "</dd></div>",
      "<div><dt>阈值</dt><dd>" + d.th + " / 255</dd></div>",
      "<div><dt>占屏</dt><dd>" + ((d.px / total) * 100).toFixed(2) + "%</dd></div>"
    ].join("");
  }

  function setActiveBlocks(f) {
    blocks.forEach(function (b) {
      b.classList.toggle("is-current", Number(b.dataset.frame) === f);
    });
  }

  function showFrame(f, opts) {
    f = Math.max(1, Math.min(55, f));
    var row = BY_F[f];
    if (!row) return;
    currentFrame = f;
    var changed = opts && opts.force !== false;
    img.src = "../media/architecture/shots/" + pad(f, 3) + ".webp";
    range.value = String(f);
    $$("#ev-ribbon button").forEach(function (b) {
      var on = Number(b.dataset.frame) === f;
      b.setAttribute("aria-selected", on ? "true" : "false");
      if (on && ribbon.scrollWidth > ribbon.clientWidth) {
        var target = b.offsetLeft - (ribbon.clientWidth - b.offsetWidth) / 2;
        ribbon.scrollTo({ left: Math.max(0, target), behavior: reduceMotion ? "auto" : "smooth" });
      }
    });
    fLabel.textContent = "帧 " + f;
    tLabel.textContent = "T+" + fmtMs(row.t);
    evTag.textContent = overlay === "diff" ? "frame_diffs.ndjson" : (overlay === "objects" ? "objects.ndjson" : "frames/");
    renderInputs(row);
    renderObjects(row);
    renderDiff(row);
    draw();
    setActiveBlocks(f);
    if (changed && !reduceMotion) {
      img.animate([{ opacity: .35 }, { opacity: 1 }], { duration: 180, easing: "ease-out" });
    }
  }

  modeButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      overlay = btn.dataset.overlay;
      modeButtons.forEach(function (b) { b.classList.toggle("is-on", b === btn); });
      showFrame(currentFrame, { force: false });
    });
  });

  ribbon.addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-frame]");
    if (btn) showFrame(Number(btn.dataset.frame));
  });
  range.addEventListener("input", function () { showFrame(Number(range.value), { force: false }); });

  ribbon.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    showFrame(currentFrame + (e.key === "ArrowRight" ? 1 : -1));
  });

  hotBtn.addEventListener("click", function () {
    hotOpen = !hotOpen;
    hotList.classList.toggle("is-open", hotOpen);
    hotBtn.setAttribute("aria-expanded", hotOpen ? "true" : "false");
  });

  document.addEventListener("keydown", function (e) {
    var stage = document.querySelector(".evidence-stage");
    if (!stage || !stage.contains(document.activeElement)) return;
    if (e.key === "[" || e.key === "ArrowLeft") {
      showFrame(currentFrame - 1);
      e.preventDefault();
    } else if (e.key === "]" || e.key === "ArrowRight") {
      showFrame(currentFrame + 1);
      e.preventDefault();
    }
  });

  $$(".ev-block").forEach(function (block) {
    block.addEventListener("mouseenter", function () {
      var f = Number(block.dataset.frame);
      if (f !== currentFrame) showFrame(f);
    });
    block.addEventListener("focusin", function () {
      var f = Number(block.dataset.frame);
      if (f !== currentFrame) showFrame(f);
    });
    block.tabIndex = 0;
  });

  function syncFromScroll() {
    var stage = $(".evidence-stage");
    if (!stage) return;
    var sr = stage.getBoundingClientRect();
    if (sr.bottom < 160 || sr.top > window.innerHeight - 120) return;
    var mid = window.innerHeight * 0.46;
    var best = null, bestDist = Infinity;
    blocks.forEach(function (b) {
      var r = b.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) return;
      var d = Math.abs(r.top + r.height * 0.5 - mid);
      if (d < bestDist) { bestDist = d; best = b; }
    });
    if (best) {
      var f = Number(best.dataset.frame);
      if (f !== currentFrame) showFrame(f);
    }
  }
  var ticking = false;
  window.addEventListener("scroll", function () {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () {
      ticking = false;
      syncFromScroll();
    });
  }, { passive: true });

  buildRibbon();
  buildTicks();
  showFrame(31, { force: false });

  /* ---------- hero object hover ---------- */
  var heroStage = $("#hero-stage");
  if (heroStage) {
    var heroRow = BY_F[31];
    var tag = $(".hit-tag", heroStage);
    var cross = $(".hit-cross", heroStage);
    heroStage.addEventListener("mousemove", function (e) {
      var rect = heroStage.getBoundingClientRect();
      var x = ((e.clientX - rect.left) / rect.width) * 800;
      var y = ((e.clientY - rect.top) / rect.height) * 600;
      var picked = pick(heroRow.boxes, x, y);
      if (picked) {
        tag.textContent = picked.n + (picked.e ? " · " + (EV_NAMES[picked.e] || picked.e.replace(/^LV_EVENT_/, "")) : "");
        cross.style.setProperty("--x", picked.r[0] + picked.r[2] / 2);
        cross.style.setProperty("--y", picked.r[1] + picked.r[3] / 2);
      }
    });
    heroStage.addEventListener("mouseleave", function () {
      tag.textContent = "hit · brew_button";
      cross.style.setProperty("--x", 502);
      cross.style.setProperty("--y", 534);
    });
  }

  function pick(boxes, x, y) {
    var best = null, bestArea = Infinity;
    boxes.forEach(function (b) {
      var r = b.r;
      if (x < r[0] || y < r[1] || x >= r[0] + r[2] || y >= r[1] + r[3]) return;
      var area = r[2] * r[3];
      if (area < bestArea) { bestArea = area; best = b; }
    });
    return best;
  }

  /* ---------- detail lookup table in inspect chapter (static markup) ---------- */
  var detailHost = document.querySelector(".inspect-panel");
  if (detailHost && SPEC.details.brew_cancel) {
    var d = SPEC.details.brew_cancel;
    var sym = d.sym || d.cb;
    var foot = detailHost.querySelector(".ip-file");
    if (foot && d.file) foot.textContent = d.file;
  }

  /* ---------- masthead meta ---------- */
  var meta = $("#masthead-meta");
  if (meta) meta.textContent = SPEC.app + " · " + SPEC.lvgl + " · " + FRAMES.length + " 帧";
})();

(function () {
  "use strict";
  var SPEC = window.VERIFY_LOOP_SPECIMEN;
  if (!SPEC) return;
  var BREW = SPEC.details.brew_cancel;
  var rows = document.querySelectorAll(".inspect-panel .ip-file");
  if (BREW && rows.length) rows[0].textContent = BREW.file || "";
  var figs = document.querySelectorAll(".inspect-figure .pickbox");
  if (SPEC.details.brew_cancel && figs.length) {
    var b = SPEC.details.brew_cancel;
    figs[0].style.setProperty("--x", b.rect[0]);
    figs[0].style.setProperty("--y", b.rect[1]);
    figs[0].style.setProperty("--w", b.rect[2]);
    figs[0].style.setProperty("--h", b.rect[3]);
  }
})();
