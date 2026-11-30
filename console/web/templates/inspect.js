(function () {
  "use strict";

  var replay = document.getElementById("replay");
  if (!replay) return;

  var logic = window.InspectLogic;
  var objectsByFrame = {};
  var currentObjects = [];
  var selectedPath = null;
  var display = MODEL.display || { width: 800, height: 600 };
  var objectFrames = {};
  (MODEL.objectFrames || []).forEach(function (frameNo) {
    objectFrames[frameNo] = true;
  });

  var el = {
    stage: document.getElementById("stage"),
    image: document.getElementById("frame-image"),
    layer: document.getElementById("object-layer"),
    hover: document.getElementById("hover-box"),
    selection: document.getElementById("sel-box"),
    card: document.getElementById("object-card"),
    cardName: document.getElementById("card-name"),
    cardClass: document.getElementById("card-class"),
    cardPath: document.getElementById("card-path"),
    cardBindings: document.getElementById("card-bindings"),
    cardBusiness: document.getElementById("card-business"),
    cardEffect: document.getElementById("card-effect"),
    cardComments: document.getElementById("card-comments"),
    cardCommentInput: document.getElementById("card-comment-input"),
    cardCommentAdd: document.getElementById("card-comment-add"),
    cardSave: document.getElementById("card-save"),
    cardDetail: document.getElementById("card-detail"),
    cardStatus: document.getElementById("card-status"),
    detail: document.getElementById("detail-drawer"),
    detailBody: document.getElementById("detail-body"),
    detailClose: document.getElementById("detail-close"),
    help: document.getElementById("help-modal"),
    helpClose: document.getElementById("help-close"),
    modeButtons: Array.prototype.slice.call(
      document.querySelectorAll("[data-mode-btn]")
    ),
    helpOpen: document.querySelector("[data-help]")
  };

  function currentFrame() {
    var hud = document.getElementById("hud-frame-no");
    var text = hud ? hud.textContent : "";
    var value = parseInt(text, 10);
    return isNaN(value) ? null : value;
  }

  function isSnapshotView() {
    var label = document.getElementById("hud-label");
    return Boolean(label && label.textContent.trim() === "SNAPSHOT");
  }

  function isLiveView() {
    return replay.dataset.liveState === "starting" ||
      replay.dataset.liveState === "running";
  }

  function modeState() {
    return {
      live: isLiveView(),
      snapshot: isSnapshotView(),
      recorded: Boolean(MODEL.recorded),
      hasFrames: replay.dataset.hasFrames === "1",
      canEvent: Boolean(MODEL.canEventMode)
    };
  }

  function availability() {
    return logic.modeAvailability(modeState());
  }

  function applyAvailability() {
    var allowed = availability();
    el.modeButtons.forEach(function (button) {
      var key = button.dataset.modeBtn;
      var enabled = key === "event" ? allowed.event : allowed.draw;
      button.disabled = !enabled;
      button.setAttribute("aria-disabled", enabled ? "false" : "true");
    });
    if (replay.dataset.mode === "event" && !allowed.event) {
      setMode("draw");
    }
  }

  function setMode(mode) {
    var allowed = availability();
    var canEvent = allowed.event && mode === "event";
    var applied = canEvent ? "event" : "draw";
    replay.dataset.mode = applied;
    el.modeButtons.forEach(function (button) {
      var isActive = button.dataset.modeBtn === applied;
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
    el.layer.hidden = applied !== "event";
    el.hover.hidden = true;
    if (el.selection) el.selection.hidden = applied !== "event";
    if (applied !== "event") closeCard();
  }

  function toggleMode() {
    var allowed = availability();
    var next = replay.dataset.mode === "event" ? "draw" : "event";
    if (next === "event" ? !allowed.event : !allowed.draw) return false;
    setMode(next);
    return true;
  }

  function stagePoint(clientX, clientY) {
    var target = el.image && el.image.naturalWidth ? el.image : el.stage;
    return logic.stagePoint(el.stage, display, clientX, clientY) || null;
  }

  function placeBox(box, rect) {
    var stageRect = el.stage.getBoundingClientRect();
    if (!stageRect.width || !stageRect.height) return;
    var scaleX = stageRect.width / display.width;
    var scaleY = stageRect.height / display.height;
    box.style.left = (rect[0] * scaleX) + "px";
    box.style.top = (rect[1] * scaleY) + "px";
    box.style.width = (rect[2] * scaleX) + "px";
    box.style.height = (rect[3] * scaleY) + "px";
  }

  function findEntry(path) {
    var objects = MODEL.bindings && MODEL.bindings.objects || {};
    return objects[path] || null;
  }

  function bindingFor(path, event) {
    var entry = findEntry(path);
    if (!entry) return null;
    var bindings = entry.bindings || [];
    for (var i = 0; i < bindings.length; i++) {
      if (bindings[i].event === event) return bindings[i];
    }
    return null;
  }

  function stateClass(state) {
    if (state === "stale_anchor" || state === "event_gone") return "binding-stale";
    if (state === "unbound") return "binding-unbound";
    return "binding-ok";
  }

  function renderCard(item, clientX, clientY) {
    selectedPath = item.path;
    el.cardName.textContent = item.name || item.path.split("/").pop();
    el.cardClass.textContent = item.klass || "";
    el.cardPath.textContent = item.path;
    var description = (MODEL.bindings.descriptions || []).filter(
      function (entry) { return entry.path === item.path; }
    )[0] || null;
    var events = item.events || [];
    el.cardBindings.innerHTML = "";
    if (!events.length) {
      var none = document.createElement("p");
      none.className = "hint";
      none.textContent = "这个对象没有注册事件。";
      el.cardBindings.appendChild(none);
    }
    events.forEach(function (event) {
      var row = document.createElement("div");
      row.className = "binding-row";
      var badge = document.createElement("span");
      badge.className = "hint " + stateClass("ok");
      badge.textContent = event.code_name || ("event " + event.code);
      var cb = document.createElement("code");
      cb.textContent = " " + (event.cb || "");
      row.appendChild(badge);
      row.appendChild(cb);
      el.cardBindings.appendChild(row);
    });
    if (description) {
      el.cardBusiness.value = description.business || "";
      el.cardEffect.value = description.effect || "";
      renderComments(description.comments || []);
    } else {
      el.cardBusiness.value = "";
      el.cardEffect.value = "";
      renderComments([]);
    }
    el.card.classList.add("open");
    var stageRect = el.stage.getBoundingClientRect();
    var left = clientX - stageRect.left + 16;
    var top = clientY - stageRect.top + 16;
    var maxLeft = stageRect.width - 300;
    var maxTop = stageRect.height - 220;
    el.card.style.left = Math.max(8, Math.min(left, maxLeft)) + "px";
    el.card.style.top = Math.max(8, Math.min(top, maxTop)) + "px";
    if (el.selection) {
      el.selection.hidden = false;
      placeBox(el.selection, item.rect);
    }
  }

  function renderBindingSource(source) {
    var note = document.createElement("p");
    note.className = "hint";
    note.textContent = "事件来自上级对象：" + source.path;
    el.cardBindings.insertBefore(note, el.cardBindings.firstChild);
    var events = source.events || [];
    events.forEach(function (event) {
      var row = document.createElement("div");
      row.className = "binding-row";
      var badge = document.createElement("span");
      badge.className = "hint " + stateClass("ok");
      badge.textContent = event.code_name || ("event " + event.code);
      var cb = document.createElement("code");
      cb.textContent = " " + (event.cb || "");
      row.appendChild(badge);
      row.appendChild(cb);
      el.cardBindings.appendChild(row);
    });
  }

  function renderComments(comments) {
    el.cardComments.innerHTML = "";
    comments.forEach(function (text) {
      var line = document.createElement("p");
      line.className = "hint";
      line.textContent = text;
      el.cardComments.appendChild(line);
    });
  }

  function closeCard() {
    el.card.classList.remove("open");
    selectedPath = null;
    if (el.selection) el.selection.hidden = true;
  }

  function openDetail() {
    if (!selectedPath) return;
    var item = logic.hitTest(currentObjects, 0, 0);
    var descriptions = (MODEL.bindings.descriptions || []).filter(
      function (entry) { return entry.path === selectedPath; }
    );
    el.detailBody.innerHTML = "";
    var heading = document.createElement("p");
    heading.className = "hint";
    heading.textContent = selectedPath;
    el.detailBody.appendChild(heading);
    descriptions.forEach(function (entry) {
      var row = document.createElement("div");
      row.className = "binding-row";
      var title = document.createElement("strong");
      title.textContent = entry.event;
      var state = document.createElement("span");
      state.className = "hint " + stateClass(entry.state);
      state.textContent = " " + entry.state;
      row.appendChild(title);
      row.appendChild(state);
      var body = document.createElement("p");
      body.textContent = entry.business || "";
      row.appendChild(body);
      if (entry.actual) {
        var actual = document.createElement("code");
        actual.className = "hint";
        actual.textContent = " → " + entry.actual.cb +
          (entry.actual.file ? " · " + entry.actual.file : "");
        row.appendChild(actual);
      }
      el.detailBody.appendChild(row);
    });
    el.detail.classList.add("open");
  }

  function closeDetail() {
    el.detail.classList.remove("open");
  }

  function openHelp() {
    el.help.classList.add("open");
  }

  function closeHelp() {
    el.help.classList.remove("open");
  }

  function loadObjects(frameNo) {
    currentObjects = objectsByFrame[frameNo] || [];
    el.layer.innerHTML = "";
    if (!currentObjects.length || !window.__inspectShowAll) return;
    currentObjects.forEach(function (item) {
      var outline = document.createElement("div");
      outline.className = "object-outline";
      placeBox(outline, item.rect);
      el.layer.appendChild(outline);
    });
  }

  function fetchObjects(frameNo) {
    if (!MODEL.objectsUrl || !frameNo || !objectFrames[frameNo]) {
      loadObjects(frameNo);
      return;
    }
    if (objectsByFrame[frameNo]) {
      loadObjects(frameNo);
      return;
    }
    fetch(MODEL.objectsUrl + "?frame=" + frameNo)
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload) return;
        objectsByFrame[frameNo] = payload.objects || [];
        loadObjects(frameNo);
      })
      .catch(function () {});
  }

  function onStageMove(event) {
    if (replay.dataset.mode !== "event") return;
    if (!availability().event) return;
    var point = stagePoint(event.clientX, event.clientY);
    if (!point) return;
    var item = logic.hitTest(currentObjects, point.x, point.y);
    if (!item) {
      el.hover.hidden = true;
      return;
    }
    el.hover.hidden = false;
    placeBox(el.hover, item.rect);
  }

  function onStageClick(event) {
    if (replay.dataset.mode !== "event") return;
    if (!availability().event) return;
    var point = stagePoint(event.clientX, event.clientY);
    if (!point) return;
    var item = logic.hitTest(currentObjects, point.x, point.y);
    if (!item) return;
    renderCard(item, event.clientX, event.clientY);
    var source = logic.bindingSource(currentObjects, item);
    if (source && source.path !== item.path) {
      renderBindingSource(source);
    }
  }

  function bindingPayload() {
    if (!selectedPath) return null;
    var objects = (MODEL.bindings.objects && JSON.parse(JSON.stringify(MODEL.bindings.objects))) || {};
    var entry = objects[selectedPath] || { alias: "", key: false, bindings: [] };
    var bindings = entry.bindings || [];
    if (!bindings.length) return null;
    bindings = bindings.map(function (binding) {
      return {
        event: binding.event,
        business: binding.business || "",
        effect: binding.effect || "",
        comments: binding.comments || []
      };
    });
    bindings[0].business = el.cardBusiness.value;
    bindings[0].effect = el.cardEffect.value;
    entry.bindings = bindings;
    objects[selectedPath] = entry;
    return {
      schema: "lvgl-verify-loop-bindings-v1",
      app: MODEL.bindings.app,
      business: MODEL.bindings.business || "",
      objects: objects
    };
  }

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
  }

  function saveCard() {
    if (!MODEL.bindings.canEdit || !selectedPath) {
      el.cardStatus.textContent = "只读会话";
      return;
    }
    var payload = bindingPayload();
    if (!payload) {
      el.cardStatus.textContent = "这个对象没有事件，先在事件标注里选带事件的对象";
      return;
    }
    postJson(MODEL.bindingsUrl, payload).then(function (response) {
      el.cardStatus.textContent = response.ok ? "已保存到应用绑定文件" : "没有写入，检查会话状态";
    }).catch(function () {
      el.cardStatus.textContent = "没有写入，检查会话状态";
    });
  }

  function addComment() {
    if (!MODEL.bindings.canEdit || !selectedPath) {
      el.cardStatus.textContent = "只读会话";
      return;
    }
    var text = el.cardCommentInput.value.trim();
    if (!text) return;
    var item = null;
    for (var i = 0; i < currentObjects.length; i++) {
      if (currentObjects[i].path === selectedPath) {
        item = currentObjects[i];
        break;
      }
    }
    var event = item && item.events && item.events.length
      ? item.events[0].code_name
      : "LV_EVENT_CLICKED";
    postJson(MODEL.bindingsUrl + "/comment", {
      app: MODEL.bindings.app,
      path: selectedPath,
      event: event,
      text: text
    }).then(function (response) {
      if (!response.ok) {
        el.cardStatus.textContent = "没有写入，检查会话状态";
        return;
      }
      el.cardCommentInput.value = "";
      el.cardStatus.textContent = "评论已记录";
    }).catch(function () {
      el.cardStatus.textContent = "没有写入，检查会话状态";
    });
  }

  el.modeButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      if (button.disabled) return;
      setMode(button.dataset.modeBtn);
    });
  });
  if (el.helpOpen) el.helpOpen.addEventListener("click", openHelp);
  if (el.helpClose) el.helpClose.addEventListener("click", closeHelp);
  el.stage.addEventListener("mousemove", onStageMove);
  el.stage.addEventListener("click", onStageClick);
  if (el.cardDetail) el.cardDetail.addEventListener("click", openDetail);
  if (el.detailClose) el.detailClose.addEventListener("click", closeDetail);
  if (el.cardSave) el.cardSave.addEventListener("click", saveCard);
  if (el.cardCommentAdd) el.cardCommentAdd.addEventListener("click", addComment);

  document.addEventListener("keydown", function (event) {
    var tag = (event.target && event.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (event.key === "Tab") {
      if (!toggleMode()) return;
      event.preventDefault();
    } else if (event.key === "Escape") {
      closeHelp();
      closeDetail();
      closeCard();
    } else if (event.key === "w" || event.key === "W") {
      var opener = document.getElementById("wb-open-frame");
      if (opener) opener.click();
    } else if (event.key === "?") {
      openHelp();
    }
  });

  function watchAvailability() {
    var targets = ["data-live-state", "data-has-frames", "data-can-event"];
    if (typeof MutationObserver === "undefined") return;
    var observer = new MutationObserver(function () {
      applyAvailability();
      fetchObjects(currentFrame());
    });
    observer.observe(replay, {
      attributes: true,
      attributeFilter: targets
    });
    var hud = document.getElementById("hud-label");
    if (hud) {
      observer.observe(hud, {
        childList: true,
        characterData: true,
        subtree: true
      });
    }
    var frameHud = document.getElementById("hud-frame-no");
    if (frameHud) {
      observer.observe(frameHud, {
        childList: true,
        characterData: true,
        subtree: true
      });
    }
  }

  watchAvailability();
  applyAvailability();
  setMode("draw");
  applyAvailability();
  fetchObjects(currentFrame());
})();
