import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

import InspectLogic from "./inspect_logic_loader.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..", "..", "..");

function object(index, parent, path, rect, extra) {
  return Object.assign(
    {
      i: index,
      parent: parent,
      path: path,
      klass: "lv_obj",
      rect: rect,
      visible: true,
      name: null,
      text: null,
      value: null,
      checked: null,
      events: []
    },
    extra || {}
  );
}

test("deepest object wins over an overlapping parent", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 800, 600]),
    object(1, 0, "screen/panel", [10, 10, 300, 300]),
    object(2, 1, "screen/panel/button", [20, 20, 80, 40])
  ];
  assert.equal(InspectLogic.hitTest(objects, 50, 35).path, "screen/panel/button");
});

test("deeper object wins over a smaller sibling", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 800, 600]),
    object(1, 0, "screen/small", [0, 0, 20, 20]),
    object(2, 0, "screen/container", [0, 0, 400, 400]),
    object(3, 2, "screen/container/child", [0, 0, 300, 300])
  ];
  assert.equal(
    InspectLogic.hitTest(objects, 10, 10).path,
    "screen/container/child"
  );
});

test("blank point falls back to the root", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 100, 100]),
    object(1, 0, "screen/panel", [10, 10, 20, 20])
  ];
  assert.equal(InspectLogic.hitTest(objects, 500, 500).path, "screen");
});

test("hidden objects are never hit", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 100, 100]),
    object(1, 0, "screen/panel", [10, 10, 20, 20], { visible: false })
  ];
  assert.equal(InspectLogic.hitTest(objects, 15, 15).path, "screen");
});

test("binding source climbs to the nearest ancestor with events", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 800, 600]),
    object(1, 0, "screen/button", [0, 0, 100, 40], {
      events: [{ code_name: "LV_EVENT_CLICKED" }]
    }),
    object(2, 1, "screen/button/label", [10, 10, 40, 20])
  ];
  const hit = InspectLogic.hitTest(objects, 20, 20);
  assert.equal(hit.path, "screen/button/label");
  assert.equal(
    InspectLogic.bindingSource(objects, hit).path,
    "screen/button"
  );
});

test("binding source falls back to the hit object without events", () => {
  const objects = [object(0, -1, "screen", [0, 0, 10, 10])];
  assert.equal(
    InspectLogic.bindingSource(objects, objects[0]).path,
    "screen"
  );
});

test("breadcrumb splits the synthetic path", () => {
  assert.deepEqual(InspectLogic.breadcrumb("screen/feed/row/btn"), [
    "screen",
    "feed",
    "row",
    "btn"
  ]);
  assert.deepEqual(InspectLogic.breadcrumb(""), []);
});

test("hit test is deterministic for the same input", () => {
  const objects = [
    object(0, -1, "screen", [0, 0, 100, 100]),
    object(1, 0, "screen/panel", [10, 10, 20, 20])
  ];
  assert.equal(
    InspectLogic.hitTest(objects, 15, 15).path,
    InspectLogic.hitTest(objects, 15, 15).path
  );
});

function randomCases(count) {
  let seed = 20261130;
  function rand(limit) {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return seed % limit;
  }
  const cases = [];
  for (let round = 0; round < count; round++) {
    const objects = [object(0, -1, "screen", [0, 0, 200, 200])];
    for (let index = 1; index < 9; index++) {
      const parent = rand(index);
      const x = rand(Math.max(1, 180));
      const y = rand(Math.max(1, 180));
      const width = 1 + rand(Math.max(1, 199 - x));
      const height = 1 + rand(Math.max(1, 199 - y));
      objects.push(
        object(index, parent, objects[parent].path + "/n" + index, [
          x,
          y,
          width,
          height
        ], { visible: rand(10) > 2 })
      );
    }
    cases.push({
      objects: objects,
      x: rand(199),
      y: rand(199)
    });
  }
  return cases;
}

test("js hit test matches the python reference on random frames", () => {
  const cases = randomCases(120);
  const script = [
    "import json, sys",
    "sys.path.insert(0, 'console')",
    "from control import objects as objects_module",
    "data = json.load(sys.stdin)",
    "out = []",
    "for case in data:",
    "    row = {'frame_no': 1, 'objects': case['objects']}",
    "    hit = objects_module.hit_test(row, case['x'], case['y'])",
    "    out.append(None if hit is None else hit['path'])",
    "print(json.dumps(out))"
  ].join("\n");
  const result = spawnSync("python", ["-I", "-c", script], {
    input: JSON.stringify(cases),
    encoding: "utf-8",
    cwd: repoRoot
  });
  assert.equal(result.status, 0, result.stderr);
  const expected = JSON.parse(result.stdout);
  const actual = cases.map((item) => {
    const hit = InspectLogic.hitTest(item.objects, item.x, item.y);
    return hit === null ? null : hit.path;
  });
  assert.deepEqual(actual, expected);
});

test("the shared logic file parses in node", () => {
  const source = readFileSync(
    join(
      here,
      "..",
      "..",
      "..",
      "..",
      "console",
      "web",
      "templates",
      "inspect_logic.js"
    ),
    "utf-8"
  );
  assert.ok(source.length > 0);
});

function modeStates() {
  const states = [];
  for (const live of [false, true]) {
    for (const snapshot of [false, true]) {
      for (const recorded of [false, true]) {
        for (const hasFrames of [false, true]) {
          for (const canEvent of [false, true]) {
            states.push({ live, snapshot, recorded, hasFrames, canEvent });
          }
        }
      }
    }
  }
  return states;
}

test("mode availability blocks both modes while live or on a snapshot", () => {
  for (const state of modeStates()) {
    const result = InspectLogic.modeAvailability(state);
    if (state.live || state.snapshot) {
      assert.equal(result.draw, false, JSON.stringify(state));
      assert.equal(result.event, false, JSON.stringify(state));
    }
  }
});

test("event mode implies draw mode and needs a recording", () => {
  for (const state of modeStates()) {
    const result = InspectLogic.modeAvailability(state);
    if (result.event) assert.equal(result.draw, true);
    const expected = Boolean(
      !state.live &&
        !state.snapshot &&
        state.recorded &&
        state.hasFrames &&
        state.canEvent
    );
    assert.equal(result.event, expected, JSON.stringify(state));
  }
});

test("draw mode is available for any replay with frames", () => {
  for (const state of modeStates()) {
    const result = InspectLogic.modeAvailability(state);
    const expected = Boolean(!state.live && !state.snapshot && state.hasFrames);
    assert.equal(result.draw, expected, JSON.stringify(state));
  }
});

function randomModeStates(count) {
  let seed = 20261130;
  function rand(limit) {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return seed % limit;
  }
  const states = [];
  for (let index = 0; index < count; index++) {
    states.push({
      live: rand(2) === 1,
      snapshot: rand(2) === 1,
      recorded: rand(2) === 1,
      hasFrames: rand(2) === 1,
      canEvent: rand(2) === 1
    });
  }
  return states;
}

test("js mode availability matches the python policy", () => {
  const states = modeStates().concat(randomModeStates(120));
  const script = [
    "import json, sys",
    "sys.path.insert(0, 'console')",
    "from web import mode_policy",
    "states = json.load(sys.stdin)",
    "out = [",
    "    mode_policy.availability(",
    "        live=state['live'], snapshot=state['snapshot'],",
    "        recorded=state['recorded'], has_frames=state['hasFrames'],",
    "        can_event=state['canEvent'],",
    "    )",
    "    for state in states",
    "]",
    "print(json.dumps(out))"
  ].join("\n");
  const result = spawnSync("python", ["-I", "-c", script], {
    input: JSON.stringify(states),
    encoding: "utf-8",
    cwd: repoRoot
  });
  assert.equal(result.status, 0, result.stderr);
  const expected = JSON.parse(result.stdout);
  const actual = states.map((state) => InspectLogic.modeAvailability(state));
  assert.deepEqual(actual, expected);
});

