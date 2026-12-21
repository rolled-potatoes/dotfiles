import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "../agents/.agents/skills/report-diagram/scripts/build.mjs";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const skill = path.join(root, "agents/.agents/skills/report-diagram");
const script = path.join(skill, "scripts/build.mjs");
const example = JSON.parse(fs.readFileSync(path.join(skill, "examples/report.spec.json"), "utf8"));
const clone = () => structuredClone(example);
const frame = (nodes, extra = {}) => ({ frames: [{ name: "1. 시험", nodes, ...extra }] });
const node = (id, x, y, extra = {}) => ({ id, text: id, x, y, ...extra });

test("example builds one file with a frame per diagram and no dangling references", () => {
  const scene = build(clone());
  const ids = new Set(scene.elements.map(e => e.id));
  const frames = scene.elements.filter(e => e.type === "frame");
  assert.equal(scene.type, "excalidraw");
  assert.deepEqual(frames.map(f => f.name), example.frames.map(f => f.name));
  assert.equal(ids.size, scene.elements.length);
  for (const e of scene.elements) {
    if (e.type !== "frame") assert.ok(ids.has(e.frameId), `${e.id} frame`);
    if (e.containerId) assert.ok(ids.has(e.containerId), `${e.id} container`);
    for (const b of e.boundElements || []) assert.ok(ids.has(b.id), `${e.id} bound ${b.id}`);
    for (const b of [e.startBinding, e.endBinding].filter(Boolean)) assert.ok(ids.has(b.elementId));
  }
});

test("style follows the user's hand-drawn diagrams", () => {
  const scene = build(clone());
  const shapes = scene.elements.filter(e => e.type !== "frame");
  assert.ok(shapes.every(e => e.roughness === 1));
  assert.ok(shapes.filter(e => e.type === "text").every(e => e.fontFamily === 5 && [20, 28].includes(e.fontSize)));
  const members = new Set(example.frames.flatMap(f => (f.groups || []).flatMap(g => g.members)).map((id, i) => id));
  const boxes = scene.elements.filter(e => ["rectangle", "diamond", "ellipse"].includes(e.type) && !e.id.includes("group."));
  for (const b of boxes) {
    const id = b.id.replace(/^f\d+\./, "");
    if (members.has(id)) assert.equal(b.backgroundColor, "#ffffff", `${b.id} inside a group stays white`);
    assert.equal(b.strokeColor, "#1e1e1e");
  }
  assert.ok(scene.elements.some(e => e.strokeStyle === "dashed"), "dashed marks a state");
});

test("rejects diagrams that break the brevity and layout rules", () => {
  const cases = [
    [frame(Array.from({ length: 11 }, (_, i) => node(`n${i}`, i * 300, 0))), /노드 11개/],
    [frame([node("a", 0, 0, { text: "하나\n둘\n셋" })]), /1~2줄/],
    [frame([node("a", 0, 0, { text: "아주 긴 업무 문장을 한 줄에 다 넣은 상자" })]), /글자가 상자보다/],
    [frame([node("a", 0, 0), node("b", 100, 0)]), /겹치거나/],
    [frame([node("a", 0, 0), node("b", 0, 150), node("c", 0, 300)], { edges: [{ from: "a", to: "c" }] }), /c.*b|b를 지나/],
    [frame([node("a", 0, 0), node("b", 400, 200)], { edges: [{ from: "a", to: "b", fromSide: "right", toSide: "left", via: [[300, 100]] }] }), /비스듬/],
    [frame([node("a", 0, 0), node("b", 0, 150)], { groups: [{ title: "그룹", color: "blue", members: ["a"] }, { title: "둘", color: "green", members: ["b"] }] }), /영역.*겹칩니다/],
    [frame([node("a", 0, 0)], { notes: ["1", "2", "3", "4"] }), /메모 4줄/],
    [frame([node("a", 0, 0), node("b", 0, 200)], { edges: [{ from: "a", to: "b", label: "이 라벨은 열여섯 글자를 훌쩍 넘는다" }] }), /라벨/],
    // 옆 상자를 아래→위로 이으면 선이 자기 상자를 지나간다.
    [frame([node("a", 0, 0), node("b", 360, 0)], { edges: [{ from: "a", to: "b", fromSide: "bottom", toSide: "top" }] }), /바깥쪽으로 나가지/],
    [frame([node("a", 0, 0), node("b", 360, 0)], { edges: [{ from: "a", to: "b", fromSide: "right", toSide: "right" }] }), /바깥에서 들어가지/],
    // 서로 다른 출발·도착을 가진 두 연결이 교차한다.
    [frame([node("a", 0, 0), node("b", 360, 300), node("c", 0, 300), node("d", 360, 0)],
      { edges: [{ from: "a", to: "b" }, { from: "c", to: "d" }] }), /가로지릅니다/],
    // 라벨이 다른 연결 위에 놓인다.
    [frame([node("a", 0, 0), node("b", 600, 0), node("c", 190, 200), node("d", 190, -200)],
      { edges: [{ from: "a", to: "b", label: "통과" }, { from: "c", to: "d", fromSide: "top", toSide: "bottom" }] }), /라벨|가로지릅니다/],
  ];
  for (const [spec, message] of cases) assert.throws(() => build(spec), message);
});

test("does not overwrite a file the user edited after the last build", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "report-diagram-"));
  const spec = path.join(dir, "spec.json"), out = path.join(dir, "report.excalidraw");
  fs.writeFileSync(spec, JSON.stringify(example));
  execFileSync(process.execPath, [script, spec, out]);
  execFileSync(process.execPath, [script, spec, out]);
  fs.appendFileSync(out, " ");
  const run = spawnSync(process.execPath, [script, spec, out], { encoding: "utf8" });
  assert.equal(run.status, 3);
  assert.match(run.stderr, /덮어쓰지 않습니다/);
});

test("routes unaligned edges with horizontal and vertical segments from the facing sides", () => {
  const spec = frame([node("a", 0, 160), node("b", 360, 0), node("c", 360, 160), node("d", 360, 320, { dashed: true })],
    { edges: [{ from: "a", to: "b" }, { from: "a", to: "c" }, { from: "a", to: "d", dashed: true }] });
  const arrows = build(spec).elements.filter(e => e.type === "arrow");
  assert.equal(arrows.length, 3);
  for (const e of arrows) {
    for (let k = 1; k < e.points.length; k++) {
      const [[x1, y1], [x2, y2]] = [e.points[k - 1], e.points[k]];
      assert.ok(Math.abs(x1 - x2) <= 1 || Math.abs(y1 - y2) <= 1, `${e.id} segment ${k} is straight`);
    }
    assert.ok(e.points.at(-1)[0] > 0, `${e.id} leaves to the right`);
  }
});
