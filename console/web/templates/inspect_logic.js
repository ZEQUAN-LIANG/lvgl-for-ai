(function (root) {
  "use strict";

  function rectContains(rect, x, y) {
    if (!Array.isArray(rect) || rect.length !== 4) return false;
    return x >= rect[0] && x < rect[0] + rect[2] &&
      y >= rect[1] && y < rect[1] + rect[3];
  }

  function indexOf(objects) {
    var map = {};
    for (var i = 0; i < objects.length; i++) map[objects[i].i] = objects[i];
    return map;
  }

  function depthTable(objects) {
    var byIndex = indexOf(objects);
    var depth = {};
    for (var i = 0; i < objects.length; i++) {
      var item = objects[i];
      var parent = byIndex[item.parent];
      depth[item.i] = parent ? depth[parent.i] + 1 : 0;
    }
    return depth;
  }

  function effectiveVisible(objects, path) {
    var byPath = {};
    var byIndex = {};
    for (var i = 0; i < objects.length; i++) {
      byPath[objects[i].path] = objects[i];
      byIndex[objects[i].i] = objects[i];
    }
    var current = byPath[path];
    while (current) {
      if (current.visible === false) return false;
      current = current.parent === undefined || current.parent === null
        ? null
        : byIndex[current.parent];
    }
    return Boolean(byPath[path]);
  }

  function hitTest(objects, x, y) {
    if (!objects || !objects.length) return null;
    var depth = depthTable(objects);
    var best = null;
    for (var i = 0; i < objects.length; i++) {
      var item = objects[i];
      if (item.visible === false) continue;
      if (!rectContains(item.rect, x, y)) continue;
      if (!effectiveVisible(objects, item.path)) continue;
      if (best === null) {
        best = item;
        continue;
      }
      var itemDepth = depth[item.i] || 0;
      var bestDepth = depth[best.i] || 0;
      if (itemDepth > bestDepth) {
        best = item;
        continue;
      }
      if (itemDepth === bestDepth) {
        var itemArea = item.rect[2] * item.rect[3];
        var bestArea = best.rect[2] * best.rect[3];
        if (itemArea < bestArea) best = item;
      }
    }
    if (best !== null) return best;
    for (var j = 0; j < objects.length; j++) {
      if (objects[j].parent === -1 || objects[j].parent === undefined) {
        return objects[j];
      }
    }
    return objects[0];
  }

  function bindingSource(objects, hit) {
    if (!hit) return null;
    var byPath = {};
    var byIndex = {};
    for (var i = 0; i < objects.length; i++) {
      byPath[objects[i].path] = objects[i];
      byIndex[objects[i].i] = objects[i];
    }
    var current = hit;
    while (current) {
      if (current.events && current.events.length) return current;
      current = current.parent === undefined || current.parent === null
        ? null
        : byIndex[current.parent];
    }
    return hit;
  }

  function stagePoint(stage, display, clientX, clientY) {
    if (!stage || !display || !display.width || !display.height) return null;
    var rect = stage.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: Math.floor(((clientX - rect.left) / rect.width) * display.width),
      y: Math.floor(((clientY - rect.top) / rect.height) * display.height)
    };
  }

  function breadcrumb(path) {
    if (!path) return [];
    return path.split("/").filter(function (segment) {
      return Boolean(segment);
    });
  }

  function modeAvailability(state) {
    var live = Boolean(state && state.live);
    var snapshot = Boolean(state && state.snapshot);
    var hasFrames = Boolean(state && state.hasFrames);
    var recorded = Boolean(state && state.recorded);
    var canEvent = Boolean(state && state.canEvent);
    var draw = !live && !snapshot && hasFrames;
    return { draw: draw, event: draw && recorded && canEvent };
  }

  var api = {
    hitTest: hitTest,
    bindingSource: bindingSource,
    effectiveVisible: effectiveVisible,
    rectContains: rectContains,
    stagePoint: stagePoint,
    breadcrumb: breadcrumb,
    modeAvailability: modeAvailability
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.InspectLogic = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
