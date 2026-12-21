#!/usr/bin/env node
// 도식 명세(JSON)를 프레임별 .excalidraw 파일 하나로 만든다. 외부 의존성이 없다.
// 사용: node build.mjs <명세.json> <출력.excalidraw> [--open]
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

const LIMITS = { nodes: 10, groups: 4, notes: 3, lines: 2, label: 16 };
const COLORS = { blue: '#a5d8ff', green: '#b2f2bb', yellow: '#ffec99', red: '#ffc9c9', orange: '#ffd8a8', violet: '#d0bfff' };
const SIZE = 20, TITLE = 28, LINE = 1.25, BOX = { w: 220, h: 70 };
const GROUP = { pad: 30, head: 50 }, FRAME = { pad: 50, gap: 160 };
const APP = 'Local Diagram';

let seed = 1;
const base = (o) => ({
  angle: 0, strokeColor: '#1e1e1e', backgroundColor: 'transparent', fillStyle: 'solid', strokeWidth: 2,
  strokeStyle: 'solid', roughness: 1, opacity: 100, groupIds: [], frameId: null, roundness: null,
  seed: seed++, version: 1, versionNonce: seed++, isDeleted: false, boundElements: [], updated: 1,
  link: null, locked: false, ...o,
});
const width = (s, size = SIZE) =>
  Math.max(...s.split('\n').map((l) => [...l].reduce((w, c) => w + (c.charCodeAt(0) > 255 ? size : size * 0.55), 0)));
const text = (id, s, x, y, o = {}) => {
  const size = o.fontSize || SIZE;
  return base({
    id, type: 'text', x, y, width: width(s, size), height: size * LINE * s.split('\n').length,
    text: s, originalText: s, fontSize: size, fontFamily: 5, lineHeight: LINE, autoResize: true,
    textAlign: o.align || 'left', verticalAlign: o.valign || 'top', containerId: o.container || null,
  });
};
const anchor = (b, side, off = 0) => {
  const p = { top: [b.x + b.w / 2, b.y], bottom: [b.x + b.w / 2, b.y + b.h],
    left: [b.x, b.y + b.h / 2], right: [b.x + b.w, b.y + b.h / 2] }[side];
  if (!p) throw new Error(`알 수 없는 방향: ${side}`);
  return side === 'left' || side === 'right' ? [p[0], p[1] + off] : [p[0] + off, p[1]];
};
const overlap = (a, b, gap = 0) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
// 선분이 상자 안쪽을 지나는지 확인한다(Liang–Barsky).
const crosses = ([x1, y1], [x2, y2], r, m = 2) => {
  let t0 = 0, t1 = 1;
  const dx = x2 - x1, dy = y2 - y1;
  for (const [p, q] of [[-dx, x1 - (r.x + m)], [dx, r.x + r.w - m - x1], [-dy, y1 - (r.y + m)], [dy, r.y + r.h - m - y1]]) {
    if (p === 0) { if (q < 0) return false; continue; }
    const t = q / p;
    if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t; } else { if (t < t0) return false; if (t < t1) t1 = t; }
  }
  return t0 < t1;
};

// 두 상자의 중심 위치로 연결할 면을 고른다. 가로 차이가 크면 좌우, 아니면 위아래다.
const sides = (a, b) => {
  const dx = b.x + b.w / 2 - (a.x + a.w / 2), dy = b.y + b.h / 2 - (a.y + a.h / 2);
  if (Math.abs(dx) > Math.abs(dy)) return dx > 0 ? ['right', 'left'] : ['left', 'right'];
  return dy > 0 ? ['bottom', 'top'] : ['top', 'bottom'];
};
const flatSide = (side) => side === 'left' || side === 'right';
// via가 없으면 면 방향에 맞춰 ㄱ자나 ㄹ자로 꺾어 잇는다.
const route = (s, sSide, t, tSide) => {
  if (Math.abs(s[0] - t[0]) <= 1 || Math.abs(s[1] - t[1]) <= 1) return [s, t];
  const sf = flatSide(sSide), tf = flatSide(tSide);
  if (sf && tf) { const mx = (s[0] + t[0]) / 2; return [s, [mx, s[1]], [mx, t[1]], t]; }
  if (!sf && !tf) { const my = (s[1] + t[1]) / 2; return [s, [s[0], my], [t[0], my], t]; }
  return sf ? [s, [t[0], s[1]], t] : [s, [s[0], t[1]], t];
};
const OUT = { right: [1, 0], left: [-1, 0], bottom: [0, 1], top: [0, -1] };
// 구간이 면의 바깥 방향(sign 1) 또는 안쪽 방향(sign -1)으로 곧게 움직이는지 확인한다.
const heads = (p, q, side, sign) => {
  const [ox, oy] = OUT[side], dx = q[0] - p[0], dy = q[1] - p[1];
  return sign * (dx * ox + dy * oy) > 0 && Math.abs(dx * oy - dy * ox) <= 1;
};
const len = (p, q) => Math.hypot(q[0] - p[0], q[1] - p[1]);
const same = (p, q) => len(p, q) <= 1;
// 수평·수직 구간 둘이 닿거나 겹치는지 확인한다.
const meets = (p1, p2, q1, q2) => {
  const r = (a, b) => [Math.min(a[0], b[0]) - 1, Math.max(a[0], b[0]) + 1, Math.min(a[1], b[1]) - 1, Math.max(a[1], b[1]) + 1];
  const [ax0, ax1, ay0, ay1] = r(p1, p2), [bx0, bx1, by0, by1] = r(q1, q2);
  return ax0 <= bx1 && bx0 <= ax1 && ay0 <= by1 && by0 <= ay1;
};

function frameScene(f, n) {
  const where = `프레임 ${n + 1}(${f.name || '이름 없음'})`;
  const fail = (m) => { throw new Error(`${where}: ${m}`); };
  if (!f.name) fail('name이 필요합니다');
  const nodes = f.nodes || [], edges = f.edges || [], groups = f.groups || [], notes = f.notes || [];
  if (nodes.length === 0) fail('노드가 없습니다');
  if (nodes.length > LIMITS.nodes) fail(`노드 ${nodes.length}개. ${LIMITS.nodes}개 이하로 묶거나 프레임을 나누세요`);
  if (groups.length > LIMITS.groups) fail(`그룹 ${groups.length}개. ${LIMITS.groups}개 이하로 줄이세요`);
  if (notes.length > LIMITS.notes) fail(`메모 ${notes.length}줄. ${LIMITS.notes}줄 이하로 줄이세요`);

  const box = {};
  for (const node of nodes) {
    if (!node.id || box[node.id]) fail(`노드 id가 없거나 중복입니다: ${node.id}`);
    if (typeof node.x !== 'number' || typeof node.y !== 'number') fail(`${node.id}: x, y가 필요합니다`);
    const lines = String(node.text || '').split('\n');
    if (!node.text || lines.length > LIMITS.lines) fail(`${node.id}: 글자는 1~${LIMITS.lines}줄이어야 합니다`);
    const b = { ...node, w: node.w || BOX.w, h: node.h || BOX.h, shape: node.shape || 'rectangle' };
    if (!['rectangle', 'diamond', 'ellipse'].includes(b.shape)) fail(`${node.id}: shape는 rectangle, diamond, ellipse 중 하나입니다`);
    const room = b.shape === 'rectangle' ? b.w - 24 : b.w * 0.55;
    if (width(node.text) > room) fail(`${node.id}: 글자가 상자보다 넓습니다. 줄을 나누거나 w를 늘리세요`);
    box[node.id] = b;
  }
  const list = Object.values(box);
  list.forEach((a, i) => list.slice(i + 1).forEach((b) => {
    if (overlap(a, b, 20)) fail(`${a.id}와 ${b.id}가 겹치거나 20px보다 가깝습니다`);
  }));

  const member = {}, areas = [];
  for (const g of groups) {
    if (!g.title || !COLORS[g.color]) fail(`그룹에는 title과 색(${Object.keys(COLORS).join(', ')})이 필요합니다`);
    if (!g.members?.length) fail(`${g.title}: members가 비었습니다`);
    for (const id of g.members) {
      if (!box[id]) fail(`${g.title}: 없는 노드 ${id}`);
      if (member[id]) fail(`${id}가 두 그룹에 속합니다`);
      member[id] = g;
    }
    const ms = g.members.map((id) => box[id]);
    const x = Math.min(...ms.map((b) => b.x)) - GROUP.pad, y = Math.min(...ms.map((b) => b.y)) - GROUP.pad - GROUP.head;
    const a = { g, x, y, w: Math.max(...ms.map((b) => b.x + b.w)) + GROUP.pad - x, h: Math.max(...ms.map((b) => b.y + b.h)) + GROUP.pad - y };
    if (width(g.title, TITLE) + 40 > a.w) fail(`${g.title}: 그룹 이름이 영역보다 넓습니다`);
    areas.push(a);
  }
  areas.forEach((a, i) => areas.slice(i + 1).forEach((b) => {
    if (overlap(a, b)) fail(`그룹 영역 ${a.g.title}와 ${b.g.title}가 겹칩니다`);
  }));
  for (const a of areas) for (const b of list) {
    if (member[b.id] !== a.g && overlap(a, b)) fail(`${b.id}가 그룹 ${a.g.title} 영역 안에 있지만 구성원이 아닙니다`);
  }

  const els = [];
  for (const a of areas) {
    els.push(base({ id: `group.${a.g.title}`, type: 'rectangle', x: a.x, y: a.y, width: a.w, height: a.h,
      backgroundColor: COLORS[a.g.color], strokeWidth: 1, opacity: 60, roundness: { type: 3 } }));
    els.push(text(`group.${a.g.title}.t`, a.g.title, a.x + 20, a.y + 12, { fontSize: TITLE }));
  }
  const shapes = {};
  for (const b of list) {
    const s = base({ id: b.id, type: b.shape, x: b.x, y: b.y, width: b.w, height: b.h,
      backgroundColor: member[b.id] ? '#ffffff' : 'transparent', strokeStyle: b.dashed ? 'dashed' : 'solid',
      roundness: { type: b.shape === 'rectangle' ? 3 : 2 } });
    const t = text(`${b.id}.t`, b.text, 0, 0, { container: b.id, align: 'center', valign: 'middle' });
    t.x = b.x + (b.w - t.width) / 2; t.y = b.y + (b.h - t.height) / 2;
    s.boundElements.push({ type: 'text', id: t.id });
    els.push(s, t);
    shapes[b.id] = s;
  }
  // 연결을 수평·수직 선으로만 잇고, 상자·다른 연결·라벨과 엉키지 않는지 확인한다.
  const routes = edges.map((e, i) => {
    const a = box[e.from], b = box[e.to];
    if (!a || !b) fail(`연결 ${i + 1}: 없는 노드 ${a ? e.to : e.from}`);
    if (e.label && [...e.label].length > LIMITS.label) fail(`연결 ${e.from}→${e.to}: 라벨은 ${LIMITS.label}자 이하로 씁니다`);
    const auto = sides(a, b);
    const fromSide = e.fromSide || auto[0], toSide = e.toSide || auto[1];
    const start = anchor(a, fromSide, e.fromOff), end = anchor(b, toSide, e.toOff);
    const path = e.via ? [start, ...e.via, end] : route(start, fromSide, end, toSide);
    const name = `연결 ${e.from}→${e.to}`;
    for (let k = 0; k < path.length - 1; k++) {
      const [[x1, y1], [x2, y2]] = [path[k], path[k + 1]];
      if (Math.abs(x1 - x2) > 1 && Math.abs(y1 - y2) > 1) {
        fail(`${name}의 ${k + 1}번째 구간이 비스듬합니다. 연결은 수평·수직으로만 잇습니다(${x1},${y1} → ${x2},${y2}). 상자 줄을 맞추거나 via를 고치세요`);
      }
    }
    if (!heads(path[0], path[1], fromSide, 1)) fail(`${name}: ${fromSide} 면에서 바깥쪽으로 나가지 않습니다. fromSide나 via를 고치세요`);
    if (!heads(path.at(-2), path.at(-1), toSide, -1)) fail(`${name}: ${toSide} 면으로 바깥에서 들어가지 않습니다. toSide나 via를 고치세요`);
    for (let k = 0; k < path.length - 1; k++) for (const r of list) {
      if (crosses(path[k], path[k + 1], r)) fail(`${name}이 ${r.id} 상자를 지나갑니다. 연결 방향(fromSide·toSide)이나 배치를 바꾸거나 via로 돌아가게 하세요`);
    }
    return { e, a, b, path, name };
  });
  routes.forEach((p, i) => routes.slice(i + 1).forEach((q) => {
    const fork = same(p.path[0], q.path[0]), join = same(p.path.at(-1), q.path.at(-1));
    if (fork || join) return;
    for (let k = 0; k < p.path.length - 1; k++) for (let m = 0; m < q.path.length - 1; m++) {
      if (meets(p.path[k], p.path[k + 1], q.path[m], q.path[m + 1])) {
        fail(`${p.name}과 ${q.name}이 겹치거나 가로지릅니다. 상자 배치를 바꾸거나 fromOff·toOff·via로 떼어 놓으세요`);
      }
    }
  }));
  const labels = [];
  routes.forEach(({ e, a, b, path, name }, i) => {
    const id = `edge${i}`;
    const xs = path.map((p) => p[0]), ys = path.map((p) => p[1]);
    const [start] = path;
    const arrow = base({ id, type: 'arrow', x: start[0], y: start[1],
      width: Math.max(...xs) - Math.min(...xs), height: Math.max(...ys) - Math.min(...ys),
      points: path.map(([x, y]) => [x - start[0], y - start[1]]), strokeStyle: e.dashed ? 'dashed' : 'solid',
      roundness: path.length > 2 ? null : { type: 2 }, lastCommittedPoint: null, startArrowhead: null, endArrowhead: 'arrow', elbowed: false,
      startBinding: { elementId: a.id, focus: 0, gap: 6 }, endBinding: { elementId: b.id, focus: 0, gap: 6 } });
    shapes[a.id].boundElements.push({ type: 'arrow', id });
    shapes[b.id].boundElements.push({ type: 'arrow', id });
    els.push(arrow);
    if (!e.label) return;
    // 가장 긴 구간의 가운데에 라벨을 둔다.
    let k = 1;
    for (let j = 1; j < path.length; j++) if (len(path[j - 1], path[j]) > len(path[k - 1], path[k])) k = j;
    const t = text(`${id}.t`, e.label, 0, 0, { container: id, align: 'center', valign: 'middle' });
    const [p0, p1] = [path[k - 1], path[k]];
    const flat = Math.abs(p0[1] - p1[1]) <= 1;
    if (len(p0, p1) < (flat ? t.width : t.height) + 20) fail(`${name}: 라벨 "${e.label}"을 놓을 구간이 짧습니다. 상자 간격을 넓히거나 라벨을 줄이세요`);
    t.x = (p0[0] + p1[0]) / 2 - t.width / 2; t.y = (p0[1] + p1[1]) / 2 - t.height / 2;
    const r = { x: t.x - 6, y: t.y - 4, w: t.width + 12, h: t.height + 8 };
    for (const n of list) if (overlap(r, n)) fail(`${name}: 라벨 "${e.label}"이 ${n.id} 상자와 겹칩니다. 상자 간격을 넓히세요`);
    for (const o of routes) if (o.e !== e) for (let j = 0; j < o.path.length - 1; j++) {
      if (crosses(o.path[j], o.path[j + 1], r, 0)) fail(`${name}: 라벨 "${e.label}"이 ${o.name}과 겹칩니다. 배치를 바꾸세요`);
    }
    for (const o of labels) if (overlap(r, o.r)) fail(`${name}: 라벨 "${e.label}"이 라벨 "${o.label}"과 겹칩니다`);
    labels.push({ r, label: e.label });
    arrow.boundElements.push({ type: 'text', id: t.id });
    els.push(t);
  });
  const left = Math.min(...els.map((e) => e.x));
  let bottom = Math.max(...els.map((e) => (e.points ? e.y + Math.max(...e.points.map((p) => p[1])) : e.y + e.height))) + 40;
  notes.forEach((s, i) => {
    if (s.includes('\n')) fail('메모는 한 줄씩 씁니다');
    els.push(text(`note${i}`, `${i + 1}. ${s}`, left, bottom));
    bottom += SIZE * LINE + 6;
  });
  return els;
}

function bounds(els) {
  const xs = [], ys = [];
  for (const e of els) {
    if (e.points) e.points.forEach(([x, y]) => { xs.push(e.x + x); ys.push(e.y + y); });
    else { xs.push(e.x, e.x + e.width); ys.push(e.y, e.y + e.height); }
  }
  return { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) };
}

export function build(spec) {
  if (!Array.isArray(spec.frames) || spec.frames.length === 0) throw new Error('frames가 비었습니다');
  const all = [];
  let top = 0;
  spec.frames.forEach((f, n) => {
    const els = frameScene(f, n), r = bounds(els), P = `f${n + 1}.`;
    const dx = FRAME.pad - r.x, dy = top + FRAME.pad - r.y;
    for (const e of els) {
      e.id = P + e.id; e.x += dx; e.y += dy; e.frameId = `${P}frame`;
      if (e.containerId) e.containerId = P + e.containerId;
      e.boundElements = e.boundElements.map((b) => ({ ...b, id: P + b.id }));
      if (e.startBinding) e.startBinding.elementId = P + e.startBinding.elementId;
      if (e.endBinding) e.endBinding.elementId = P + e.endBinding.elementId;
      all.push(e);
    }
    const h = r.h + FRAME.pad * 2;
    all.push(base({ id: `${P}frame`, type: 'frame', name: f.name, x: 0, y: top, width: r.w + FRAME.pad * 2, height: h,
      strokeColor: '#bbb', roughness: 0, boundElements: null }));
    top += h + FRAME.gap;
  });
  return { type: 'excalidraw', version: 2, source: 'report-diagram', elements: all,
    appState: { viewBackgroundColor: '#ffffff', gridSize: null }, files: {} };
}

const sha = (s) => createHash('sha256').update(s).digest('hex');
const stamp = (out) => `${out}.built`;

function main(argv) {
  const args = argv.filter((a) => a !== '--open');
  if (args.length !== 2) {
    console.error('사용: node build.mjs <명세.json> <출력.excalidraw> [--open]');
    return 2;
  }
  const [specPath, out] = args;
  // 사용자가 앱에서 고친 파일은 덮어쓰지 않는다. 마지막 생성본의 해시와 비교한다.
  if (fs.existsSync(out)) {
    const last = fs.existsSync(stamp(out)) ? fs.readFileSync(stamp(out), 'utf8').trim() : '';
    if (last !== sha(fs.readFileSync(out, 'utf8'))) {
      console.error(`${out}이 마지막 생성 뒤에 바뀌었습니다. 덮어쓰지 않습니다. 새 파일 이름을 쓰거나 사용자에게 확인하세요.`);
      return 3;
    }
  }
  const content = JSON.stringify(build(JSON.parse(fs.readFileSync(specPath, 'utf8'))), null, 1);
  fs.writeFileSync(out, content);
  fs.writeFileSync(stamp(out), sha(content));
  console.log(out);
  if (argv.includes('--open')) {
    try {
      execFileSync('open', ['-a', APP, out], { stdio: 'ignore' });
    } catch {
      console.error(`${APP} 앱으로 열지 못했습니다. 파일 경로를 보고에 적으세요.`);
    }
  }
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
}
