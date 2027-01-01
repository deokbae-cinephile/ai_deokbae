import { model } from './faceModel.ts'

export type Mood = 'idle' | 'listen' | 'think' | 'speak' | 'done' | 'miss' | 'sleep'

const VS = `#version 300 es
layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec3 c; layout(location=3) in vec2 k;
uniform float t, open, lid, curve, wide, lookX, lookY, sleep, yaw, pitch, roll, px, dot_;
out vec3 col, pos; out float kind, light, rim;
const vec3 R = vec3(49., 58., 47.); const float E = 2.15;
// 눈 가운데 선의 높이: curve가 -면 감은 눈(‿)
float brow(float x) { return -4. + lookY + curve * (.5 - x * x / 37.21); }
// 웃을 때 입 윗선: 입꼬리는 올라가고 가운데는 조금 내려감. u는 입 가운데 0, 끝 ±1
float grin(float u) { return -27. + (wide - 1.) / .35 * (3.4 * u * u - 1.2); }
void main() {
  vec3 q = p, m = n;
  kind = k.x; pos = p;
  if (kind == 1. || kind == 2. || kind == 4.) {                    // 눈 모양과 시선, 입 벌림
    if (kind == 1.) {
      float x = p.x - sign(p.x) * 20.;
      q.x += lookX; q.y = brow(x) + (p.y + 4.) * lid;
    } else if (kind == 4.) { q.x += lookX * .5; q.y += lookY; // 눈썹은 시선을 따라 조금 움직임
    } else { q.x = p.x * wide; q.y = grin(p.x / 12.9) + (p.y + 27.) * open; }
    q.z = R.z * pow(max(0., 1. - pow(abs(q.x) / R.x, E) - pow(abs(q.y) / R.y, E)), 1. / E) + p.z;
    m = normalize(vec3(q.x / (R.x * R.x), q.y / (R.y * R.y), q.z / (R.z * R.z)));
  }
  if (dot_ > .5) q += m * .35;
  q *= 1. + mix(.006 * sin(t * 1.6), .014 * sin(t * .9), sleep); // 숨쉬기: 잘 때는 느리고 깊게
  float a = cos(yaw), b = sin(yaw), d = cos(pitch), e = sin(pitch);
  mat3 turn = mat3(cos(roll), sin(roll), 0., -sin(roll), cos(roll), 0., 0., 0., 1.) * mat3(1., 0., 0., 0., d, e, 0., -e, d) * mat3(a, 0., -b, 0., 1., 0., b, 0., a);
  q = turn * q; m = turn * m;
  float w = 1. - q.z / 700.;                          // 원근은 약하게: 원본의 비율을 지킨다
  gl_Position = vec4(q.xy / 68., (-q.z / 200. - dot_ * .008) * w, w);
  float face = max(m.z, 0.);
  gl_PointSize = px / 136. * 1.45 * .9 / w * mix(.62, 1., face); // 옆으로 누운 점은 작게
  bool hide = m.z < -.05;
  if (kind == 0. && p.z > 0.) {                       // 지금 표정의 눈과 입 뒤에 있는 점은 비치지 않게 숨김
    float x = p.x - sign(p.x) * 20. - lookX;
    hide = hide || (abs(x) < 6.75 && abs(p.y - brow(x)) < lid * sqrt(max(0., 37.21 - x * x)) + .65);
    float lx = p.x / wide, top = grin(lx / 12.9), deep = sqrt(max(0., 166.4 - lx * lx)) * open;
    hide = hide || (abs(lx) < 13.4 && p.y < top + .6 && p.y > top - .6 - deep);
  }
  if (dot_ > .5 && hide) gl_Position = vec4(2., 2., 2., 1.);
  light = .93 + .24 * max(0., dot(m, normalize(vec3(-.45, .6, .66))));
  if (kind == 2.) light = 1.;                       // 입은 원본에서 가장 밝은 곳
  rim = pow(1. - face, 3.);
  col = c;
}`
const FS = `#version 300 es
precision highp float;
in vec3 col, pos; in float kind, light, rim;
uniform float dot_, sleep; out vec4 o;
float box(vec2 q, float hw, float top, float bottom, float r) {
  vec2 d = vec2(abs(q.x) - hw, abs(q.y - (top + bottom) * .5) - (top - bottom) * .5) + r;
  return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r;
}
float softMax(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return max(a, b) + h * h * k * .25; }
// 위의 skinShape와 같은 식
float skin(vec3 q) {
  float top = box(q.xy, 20.5, -18., -50., 9.), side = box(q.xy, 25., -29., -48., 9.), tip = box(q.xy, 17., -40., -90., 9.);
  return -softMax(-softMax(softMax(-top, -side, 12.), -tip, 12.), 4. - q.z, 10.);
}
void main() {
  vec3 c = col; float a = 1.;
  if (dot_ > .5) {
    float r = length(gl_PointCoord - .5) * 2., f = fwidth(r);
    a = 1. - smoothstep(1. - f * 1.5, 1., r);
    if (a < .05) discard;
    c *= 1.06 - .16 * r * r;                          // 점마다 가운데가 살짝 밝은 구슬
  } else {
    if (kind < .5) {                                  // 바탕의 수염 경계는 화면 픽셀 단위로 또렷하게
      vec3 r = pow(abs(pos) / vec3(49., 58., 47.), vec3(2.15));
      float s = skin(pos * pow(r.x + r.y + r.z, -1. / 2.15)); // 높이 차이를 뺀 겉면에서 잰다
      float f = max(fwidth(s), .001);
      c = mix(vec3(40., 190., 18.), vec3(16., 92., 8.), smoothstep(-min(f, 1.), min(f, 1.), s)) / 255.;
    }
    c *= .86;
  }
  if (kind > 1.5 && kind < 2.5) c = col;               // 입: 원본처럼 무늬 없이 고르게
  else c = c * light + vec3(.05, .24, .03) * rim * .7;      // 가장자리 빛: 어두운 배경에서 머리 윤곽을 살림
  o = vec4(c * (1. - .5 * sleep) * a, a);              // 연결이 끊기면 어두워짐
}`

const NAMES = [
  't',
  'open',
  'lid',
  'curve',
  'wide',
  'lookX',
  'lookY',
  'sleep',
  'yaw',
  'pitch',
  'roll',
  'px',
  'dot_',
] as const

// 상태별 눈과 입: lid 눈 높이, curve 눈 휘어짐, wide 입 너비와 입꼬리, open 입 벌림
const SHAPES: Record<Mood, { lid: number; curve: number; wide: number; open: number }> = {
  idle: { lid: 1, curve: 0, wide: 1, open: 1 },
  listen: { lid: 1.08, curve: 0, wide: 1, open: 1 },
  think: { lid: 1, curve: 0, wide: 1, open: 0.55 },
  speak: { lid: 1, curve: 0, wide: 1, open: 1 },
  done: { lid: 1, curve: 0, wide: 1.35, open: 1.15 },
  miss: { lid: 1, curve: 0, wide: 1, open: 0.35 },
  sleep: { lid: 0.2, curve: -2.6, wide: 1, open: 0.2 },
}

/** 캔버스에 얼굴을 그린다. level은 지금 나는 목소리의 크기(0~1). WebGL2가 없으면 null */
export function drawFace(canvas: HTMLCanvasElement, level: () => number) {
  const gl = canvas.getContext('webgl2', { antialias: true })
  if (!gl) return null
  const prog = gl.createProgram()
  for (const [type, src] of [
    [gl.VERTEX_SHADER, VS],
    [gl.FRAGMENT_SHADER, FS],
  ] as const) {
    const s = gl.createShader(type)
    if (!s) return null
    gl.shaderSource(s, src)
    gl.compileShader(s)
    gl.attachShader(prog, s)
  }
  gl.linkProgram(prog)
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null
  gl.useProgram(prog)
  const at = NAMES.map((name) => gl.getUniformLocation(prog, name))
  const vao = (data: Float32Array) => {
    const v = gl.createVertexArray()
    gl.bindVertexArray(v)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW)
    ;[
      [3, 0],
      [3, 12],
      [3, 24],
      [2, 36],
    ].forEach(([n, from], i) => {
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i, n, gl.FLOAT, false, 44, from)
    })
    return v
  }
  const dotVao = vao(model.dots)
  const meshVao = vao(model.mesh)
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, model.index, gl.STATIC_DRAW)
  gl.enable(gl.DEPTH_TEST)
  gl.enable(gl.BLEND)
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)

  const quiet = matchMedia('(prefers-reduced-motion: reduce)')
  let mood: Mood = 'idle'
  let since = 0
  let last = 0
  let frame = 0
  let yaw = 0,
    pitch = 0,
    roll = 0,
    nod = 0
  let open = 1,
    lid = 1,
    curve = 0,
    wide = 1,
    lookX = 0,
    lookY = 0,
    sleep = 0

  function draw(ms: number) {
    // 움직임을 줄이라고 했으면 상태가 바뀔 때만 한 번 그린다
    const still = quiet.matches
    const t = still ? 0 : ms / 1000
    const dt = Math.min(0.05, Math.max(0, t - last))
    last = t
    const ease = (from: number, to: number, speed: number) =>
      still ? to : from + (to - from) * (1 - Math.exp(-dt * speed))
    const px = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2))
    if (canvas.width !== px) canvas.width = canvas.height = px
    const shape = SHAPES[mood]
    const passed = t - since
    const talking = mood === 'speak' && !still
    open = ease(open, talking ? 0.3 + 1.05 * level() : shape.open, talking ? 18 : 6)
    lid = ease(lid, shape.lid, 8)
    curve = ease(curve, shape.curve, 8)
    wide = ease(wide, shape.wide, 8)
    sleep = ease(sleep, mood === 'sleep' ? 1 : 0, 3)
    // 시선: 생각할 때 위를 보며 좌우로 천천히 옮김
    lookX = ease(lookX, mood === 'think' ? Math.sin(t * 0.9) * 3.4 : 0, 4)
    lookY = ease(lookY, mood === 'think' ? 3 : 0, 4)
    // 고개: 들을 때는 살짝 기울여 귀 기울이고, 완료는 두 번 끄덕, 못 알아들으면 갸웃, 끊기면 숙임
    const nodding = mood === 'done' && !still && passed < 1.6 ? 0.17 * Math.sin((passed / 0.8) * Math.PI) ** 2 : 0
    nod = ease(nod, mood === 'sleep' ? 0.2 : mood === 'listen' ? 0.05 : nodding, 8)
    roll = ease(roll, mood === 'miss' ? 0.18 : mood === 'listen' ? 0.07 : 0, 5)
    const swaying = mood === 'idle' || mood === 'speak' || mood === 'think'
    yaw = ease(yaw, swaying ? Math.sin(t * 0.6) * 0.42 : 0, 6)
    pitch = ease(pitch, Math.sin(t * 0.43) * 0.08, 6)
    const phase = t % 4.4
    const blink =
      still || phase > 0.2 || mood === 'done' || mood === 'sleep' ? 1 : 1 - 0.92 * Math.sin((phase / 0.2) * Math.PI)
    gl!.viewport(0, 0, px, px)
    gl!.clearColor(0, 0, 0, 0)
    gl!.clear(gl!.COLOR_BUFFER_BIT | gl!.DEPTH_BUFFER_BIT)
    ;[t, open, lid * blink, curve, wide, lookX, lookY, sleep, yaw, pitch + nod, roll, px, 0].forEach((v, i) =>
      gl!.uniform1f(at[i], v),
    )
    gl!.bindVertexArray(meshVao)
    gl!.drawElements(gl!.TRIANGLES, model.index.length, gl!.UNSIGNED_INT, 0)
    gl!.uniform1f(at[12], 1)
    gl!.bindVertexArray(dotVao)
    gl!.drawArrays(gl!.POINTS, 0, model.dots.length / 11)
    frame = still ? 0 : requestAnimationFrame(draw)
  }
  const again = () => {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(draw)
  }
  quiet.addEventListener('change', again)
  const resized = new ResizeObserver(again)
  resized.observe(canvas)
  return {
    show(next: Mood) {
      mood = next
      since = performance.now() / 1000
      again()
    },
    stop() {
      cancelAnimationFrame(frame)
      quiet.removeEventListener('change', again)
      resized.disconnect()
    },
  }
}
