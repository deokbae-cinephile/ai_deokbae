/* 덕배 얼굴의 모양: 2027-01-01에 확정한 견본(민머리 5번)을 그대로 옮긴 것이라 치수를 바꾸지 않는다 */
type V = number[]
type Line = V[]
type Shape = (x: number, y: number) => number

/* 모든 치수는 원본 그림(128×128)의 픽셀을 재서 얻은 값이다.
   모형 좌표: 원본 1픽셀 = 1, 가운데 (63.5, 63.5)가 원점, y는 위쪽이 +. */
const DARK = [16, 92, 8],
  SKIN = [40, 190, 18],
  MOUTH = [57, 255, 20]
const R = [49, 58, 47],
  E = 2.15 // 머리: 원본 윤곽에 맞춘 초타원체의 반지름과 지수
const STEP = 1.45 // 점 간격
const EYE = { x: 20, y: -4, r: 6.1 }
const LIP = { top: -27, cy: -26.5, r: 12.9 } // 입: 위가 평평한 반원

// ── 모양: 값이 음수면 안쪽 ─────────────────────────────
const box = (x: number, y: number, hw: number, top: number, bottom: number, r: number) => {
  const qx = Math.abs(x) - hw + r,
    qy = Math.abs(y - (top + bottom) / 2) - (top - bottom) / 2 + r
  return Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - r
}
// 두 모양이 만나는 모서리를 둥글게 잇는 max
const softMax = (a: number, b: number, k: number) => {
  const h = Math.max(k - Math.abs(a - b), 0) / k
  return Math.max(a, b) + (h * h * k) / 4
}
// 피부 = 수염이 아닌 곳 전부(민머리). 값이 음수면 피부, 양수면 수염
function skinShape([x, y, z]: V) {
  // 참고 캐릭터의 수염: 눈 아래에서 시작해 입을 감싸고 턱 끝으로 좁아짐
  const top = box(x, y, 20.5, -18, -50, 9),
    side = box(x, y, 25, -29, -48, 9),
    tip = box(x, y, 17, -40, -90, 9)
  const beard = softMax(softMax(-top, -side, 12), -tip, 12) // 양수면 수염
  return -softMax(-beard, 4 - z, 10)
}
const lipShape: Shape = (x, y) => Math.max(Math.hypot(x, y - LIP.cy) - LIP.r, y - LIP.top)

// ── 머리 겉면 ───────────────────────────────────────
const unit = (v: V): V => {
  const l = Math.hypot(...v) || 1
  return v.map((a) => a / l)
}
const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}
function base(d: V): V {
  const k = d.reduce((s, v, i) => s + Math.abs(v / R[i]) ** E, 0) ** (-1 / E)
  return d.map((v) => v * k)
}
// 짧게 깎은 수염: 피부보다 1.2픽셀만 높고 경계가 완만하다
function surface(d: V) {
  const b = base(d)
  const n = unit(b.map((v, i) => (Math.sign(v) * Math.abs(v / R[i]) ** (E - 1)) / R[i]))
  const s = skinShape(b)
  const h = -0.8 - 1.2 * smooth(2.5, -2.5, s) + 3 * smooth(0, 13, s) * smooth(-40, -56, b[1]) // 턱 끝 수염은 아래로 조금 나옴
  return { b, p: b.map((v, i) => v + n[i] * h) }
}
// 살짝 옆 점들과의 차이로 구한 법선: 경계의 턱에도 빛이 걸린다
function normal(d: V): V {
  const u = unit(Math.abs(d[1]) < 0.9 ? [d[2], 0, -d[0]] : [1, 0, 0])
  const v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
  const at = (a: V, s: number) => surface(unit(d.map((q, i) => q + a[i] * s))).p
  const e = 0.012,
    a = at(u, e),
    b = at(u, -e),
    c = at(v, e),
    f = at(v, -e)
  const s = a.map((q, i) => q - b[i]),
    t = c.map((q, i) => q - f[i])
  const n = unit([s[1] * t[2] - s[2] * t[1], s[2] * t[0] - s[0] * t[2], s[0] * t[1] - s[1] * t[0]])
  return n[0] * d[0] + n[1] * d[1] + n[2] * d[2] < 0 ? n.map((q) => -q) : n
}
const fib = (i: number, n: number): V => {
  const y = 1 - (2 * (i + 0.5)) / n,
    r = Math.sqrt(1 - y * y),
    a = i * 2.399963229728653
  return [Math.cos(a) * r, y, Math.sin(a) * r]
}

// 수염 경계까지의 겉면 거리(f)와, 겉면을 따라 경계에서 멀어지는 방향(g)
function edge(b: V) {
  const n = unit(b.map((v, i) => (Math.sign(v) * Math.abs(v / R[i]) ** (E - 1)) / R[i]))
  const e = 0.05,
    grad = [0, 1, 2].map((i) => {
      const hi = [...b],
        lo = [...b]
      hi[i] += e
      lo[i] -= e
      return (skinShape(hi) - skinShape(lo)) / (2 * e)
    })
  const dot = grad.reduce((s, v, i) => s + v * n[i], 0),
    flat = grad.map((v, i) => v - n[i] * dot)
  return { f: skinShape(b) / Math.max(Math.hypot(...flat), 0.3), g: unit(flat), n }
}

// ── 꼭짓점 자료: 위치3 법선3 색3 종류1 난수1 ───────────────
// 종류: 0 머리, 1 눈, 2 입, 3 귀, 4 눈썹
const dots: number[] = [],
  mesh: number[] = [],
  index: number[] = []
const add = (to: number[], p: V, n: V, c: V, kind: number) =>
  to.push(...p, ...n, c[0] / 255, c[1] / 255, c[2] / 255, kind, Math.random())
const count = () => mesh.length / 11

// 머리 바탕(점 뒤를 막는 면)
const LON = 200,
  LAT = 140
for (let j = 0; j <= LAT; j++)
  for (let i = 0; i <= LON; i++) {
    const a = (i / LON) * Math.PI * 2,
      b = (j / LAT) * Math.PI
    const d = [Math.sin(b) * Math.sin(a), Math.cos(b), Math.sin(b) * Math.cos(a)]
    add(mesh, surface(d).p, normal(d), DARK, 0)
    if (i < LON && j < LAT) {
      const q = j * (LON + 1) + i
      index.push(q, q + LON + 1, q + 1, q + 1, q + LON + 1, q + LON + 2)
    }
  }
// 머리 점: 고르게 뿌리되 수염 경계 근처는 비우고, 그 자리에 윤곽을 따라 두 줄을 놓는다
for (let i = 0; i < 18000; i++) {
  const d = fib(i, 18000),
    { b, p } = surface(d),
    { f } = edge(b)
  if (Math.abs(f) < STEP * 0.92) continue
  add(dots, p, normal(d), f > 0 ? DARK : SKIN, 0)
}
const arc = (cx: number, cy: number, r: number, from: number, to: number): Line =>
  Array.from({ length: 60 }, (_, i) => {
    const a = ((from + ((to - from) * i) / 59) * Math.PI) / 180
    return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]
  })
// 닫힌 선을 같은 간격으로 다시 나눔
function even(line: Line, step: number): Line {
  const pts = [...line, line[0]],
    len = [0]
  for (let i = 1; i < pts.length; i++)
    len.push(len[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
  const total = len[len.length - 1],
    n = Math.round(total / step),
    out: Line = []
  for (let k = 0, i = 1; k < n; k++) {
    const at = (k / n) * total
    while (len[i] < at) i++
    const t = (at - len[i - 1]) / (len[i] - len[i - 1] || 1)
    out.push([0, 1].map((c) => pts[i - 1][c] + (pts[i][c] - pts[i - 1][c]) * t))
  }
  return out
}
// 선을 모양의 바깥(+)·안쪽(-)으로 옮김
const offset = (line: Line, shape: Shape, by: number): Line =>
  line.map(([x, y]) => {
    let q = [x, y]
    for (let i = 0; i < 8; i++) {
      const f = shape(q[0], q[1]) - by,
        g = [shape(q[0] + 0.05, q[1]) - shape(q[0] - 0.05, q[1]), shape(q[0], q[1] + 0.05) - shape(q[0], q[1] - 0.05)]
      const l = Math.hypot(...g) || 1
      q = q.map((v, c) => v - (g[c] / l) * f * 0.8)
    }
    return q
  })
// 수염 경계를 겉면 위에서 한 바퀴 따라가며 안팎으로 한 줄씩 점을 놓는다
for (const [by, c] of [
  [-STEP / 2, SKIN],
  [STEP / 2, DARK],
] as const) {
  const settle = (b: V): V => {
    // 경계에서 by만큼 떨어진 자리로 옮김
    for (let i = 0; i < 12; i++) {
      const { f, g } = edge(b)
      b = base(unit(b.map((v, k) => v - g[k] * (f - by) * 0.7)))
    }
    return b
  }
  const walk = (b: V, step: number) => {
    const { g, n } = edge(b),
      t = [n[1] * g[2] - n[2] * g[1], n[2] * g[0] - n[0] * g[2], n[0] * g[1] - n[1] * g[0]]
    return settle(base(unit(b.map((v, k) => v + t[k] * step))))
  }
  const begin = settle(base(unit([0, -22, 40]))),
    line = [begin]
  for (let i = 0; i < 4000; i++) {
    const b = walk(line[line.length - 1], 0.3)
    line.push(b)
    if (i > 20 && Math.hypot(...b.map((v, k) => v - begin[k])) < 0.3) break
  }
  const every = line.length / Math.round((line.length * 0.3) / STEP)
  for (let i = 0; i < line.length - every / 2; i += every) {
    const d = unit(line[Math.round(i)] ?? begin)
    add(dots, surface(d).p, normal(d), c, 0)
  }
}
// 눈·입: 앞면에 얹는 조각. z에는 겉면에서 떠 있는 높이만 넣고 실제 깊이는 셰이더가 구한다
function patch(line: Line, shape: Shape, center: V, height: number, dome: number, c: V, kind: number) {
  const [cx, cy] = center,
    first = count(),
    rings = 8
  const rise: Shape = (x, y) => height + dome * smooth(0, -6, shape(x, y))
  for (let r = 0; r <= rings; r++)
    for (const [x, y] of line) {
      const q = [cx + ((x - cx) * r) / rings, cy + ((y - cy) * r) / rings]
      add(mesh, [...q, r === rings ? -1 : rise(q[0], q[1])], [0, 0, 1], c, kind) // 가장자리는 겉면 안으로 넣어 틈을 막음
    }
  const n = line.length
  for (let r = 0; r < rings; r++)
    for (let i = 0; i < n; i++) {
      const a = first + r * n + i,
        b = first + r * n + ((i + 1) % n)
      index.push(a, a + n, b, b, a + n, b + n)
    }
  for (const [x, y] of even(offset(line, shape, -STEP / 2), STEP)) add(dots, [x, y, rise(x, y)], [0, 0, 1], c, kind)
  for (let j = -12; j <= 12; j++)
    for (let i = -12; i <= 12; i++) {
      const x = cx + (i + (j & 1) / 2) * STEP,
        y = cy + j * STEP * 0.866
      if (shape(x, y) < -STEP * 1.35) add(dots, [x, y, rise(x, y)], [0, 0, 1], c, kind)
    }
}
for (const s of [-1, 1]) {
  const shape: Shape = (x, y) => Math.hypot(x - s * EYE.x, y - EYE.y) - EYE.r
  patch(even(arc(s * EYE.x, EYE.y, EYE.r, 0, 354), 0.6), shape, [s * EYE.x, EYE.y], -0.6, 1.6, DARK, 1)
}
// 눈썹: 눈 바로 위의 굵은 일자
for (const s of [-1, 1]) {
  const shape: Shape = (x, y) => box(x - s * 21, y, 10.5, 11, 4.4, 2.4)
  const corner = (cx: number, cy: number, from: number) => arc(s * 21 + cx, cy, 2.4, from, from + 90)
  const line = [...corner(8.1, 8.6, 0), ...corner(-8.1, 8.6, 90), ...corner(-8.1, 6.8, 180), ...corner(8.1, 6.8, 270)]
  patch(even(line, 0.6), shape, [s * 21, 7.7], 0.2, 0.9, DARK, 4)
}
const lipLine = arc(0, LIP.cy, LIP.r, -2.2, -177.8)
patch(even(lipLine, 0.6), lipShape, [0, -32], 0.7, 0.6, MOUTH, 2)

// 귀: 원본의 반지름 12.5 원.
const EAR = { x: 43, y: -7.5, r: [12.5, 12.6, 7.5] }
function ear(d: V, s: number) {
  return {
    p: [s * (EAR.x + d[0] * EAR.r[0]), EAR.y + d[1] * EAR.r[1], -3 + d[2] * EAR.r[2]],
    n: unit([(s * d[0]) / EAR.r[0], d[1] / EAR.r[1], d[2] / EAR.r[2]]),
  }
}
for (const s of [-1, 1]) {
  const first = count(),
    W = 48,
    H = 32
  for (let j = 0; j <= H; j++)
    for (let i = 0; i <= W; i++) {
      const a = (i / W) * Math.PI * 2,
        b = (j / H) * Math.PI
      const { p, n } = ear([Math.sin(b) * Math.sin(a), Math.cos(b), Math.sin(b) * Math.cos(a)], s)
      add(mesh, p, n, SKIN, 3)
      if (i < W && j < H) {
        const q = first + j * (W + 1) + i
        index.push(q, q + W + 1, q + 1, q + 1, q + W + 1, q + W + 2)
      }
    }
  for (let i = 0; i < 760; i++) {
    const { p, n } = ear(fib(i, 760), s)
    if (p.reduce((k, v, c) => k + Math.abs(v / R[c]) ** E, 0) < 0.97) continue // 머리 속에 묻힌 점
    add(dots, p, n, SKIN, 3)
  }
}

/** 그릴 점과 면. 꼭짓점 하나는 숫자 11개다 */
export const model = { dots: new Float32Array(dots), mesh: new Float32Array(mesh), index: new Uint32Array(index) }
