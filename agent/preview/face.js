/* The agent's face: one WebGL shape that is a face, a listener with a headset, four voice bars, or a worker at a laptop.
   Every value is a spring, so any state can interrupt any other halfway and still flow.

   Needs <canvas id="face">. Optional: data-cy (height on screen, 0 = top), data-fit (bigger = smaller face).
     voiceFace.setState("idle" | "listening" | "speaking" | "working")
     voiceFace.gesture("joy" | "calm" | "curious" | "stare" | "dizzy" | "giggle" | "hello" | "doubt" | "meh" | "sleepy" | "wink")
     voiceFace.setLevel(0..1)   loudness, ~30-60 times a second; without it a fake voice is used
   Gestures play by themselves when idle. Clicking the face plays the next one. */
(() => {
"use strict";
const FRAG = `precision highp float;
uniform vec3 uView;
uniform vec4 uPose;
uniform vec4 uBar[4];
uniform float uRound;
uniform vec4 uEye[2];
uniform float uSmile;
uniform vec4 uCup[2];
uniform vec2 uFront;
uniform vec4 uBand;
uniform vec4 uHead;
uniform vec4 uBoomA;
uniform vec2 uBoomB;
uniform vec2 uMood;
uniform vec4 uLaptop;
uniform float uGlow;

float ell(vec2 p, vec2 r) {
  float a = length(p / r), b = length(p / (r * r));
  return b < 1e-4 ? -min(r.x, r.y) : a * (a - 1.) / b;
}
float cap(vec2 p, vec2 s) {
  float r = min(s.x, s.y);
  vec2 q = abs(p) - s + r;
  return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}
float smin(float a, float b, float k) {
  if (k < 1e-4) return min(a, b);
  float h = max(k - abs(a - b), 0.) / k;
  return min(a, b) - h * h * k * .25;
}
float curve(vec2 p, vec2 a, vec2 b, vec2 c) {
  float best = 1e3; vec2 last = a;
  for (int i = 1; i <= 14; i++) {
    float t = float(i) / 14.;
    vec2 q = mix(mix(a, b, t), mix(b, c, t), t), e = q - last, w = p - last;
    best = min(best, length(w - e * clamp(dot(w, e) / max(dot(e, e), 1e-6), 0., 1.)));
    last = q;
  }
  return best;
}
float box(vec2 p, vec2 s, float r) {
  vec2 q = abs(p) - s + r;
  return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}
float line(vec2 p, vec2 a, vec2 b, float r) {
  vec2 e = b - a, w = p - a;
  return length(w - e * clamp(dot(w, e) / dot(e, e), 0., 1.)) - r;
}
float arc(vec2 p) {
  vec2 a = vec2(abs(p.x), p.y + .1);
  return (a.x * .5 < a.y * .866 ? abs(length(a) - .17) : length(a - .17 * vec2(.866, .5))) - .06;
}
float slanted(vec2 p, float height, float from, float to) {
  float lid = height + .24 * p.x;
  float eye = max(box(p - vec2(0., -.02), vec2(.135, .17), .035), p.y - lid);
  return min(eye, line(p, vec2(from, height + .24 * from), vec2(to, height + .24 * to), .034));
}
float gesture(float kind, vec2 p, float side, float gap) {
  vec2 o = vec2(p.x * side, p.y);
  if (kind < 1.5) return arc(p);
  if (kind < 2.5) return arc(vec2(p.x, -p.y - .12));
  if (kind < 3.5) return box(p, vec2(.15, .175), .055);
  if (kind < 4.5) return box(p, vec2(.066, .235), .025);
  if (kind < 5.5) return min(line(p, vec2(-.125), vec2(.125), .046), line(p, vec2(-.125, .125), vec2(.125, -.125), .046));
  if (kind < 6.5) return min(line(o, vec2(.14, .125), vec2(-.12, 0.), .046), line(o, vec2(.14, -.125), vec2(-.12, 0.), .046));
  if (kind < 7.5) return min(length(p) - .115, line(o, vec2(0.), vec2(-gap, 0.), .02));
  if (kind < 8.5) return side < 0. ? slanted(p, -.03, -.22, .11) : slanted(p, .1, -.11, .22);
  if (kind < 9.5) return min(box(o - vec2(0., -.07), vec2(.15, .085), .03), curve(o, vec2(-.12, .0), vec2(.1, -.01), vec2(.21, .13)) - .032);
  if (kind < 10.5) return curve(o, vec2(-.15, -.08), vec2(.08, -.1), vec2(.2, .07)) - .046;
  return side < 0. ? line(p, vec2(-.15, .05), vec2(.14, -.03), .05) : box(p, vec2(.15, .175), .055);
}
mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

void main() {
  float px = 1. / uView.z;
  vec2 p = (gl_FragCoord.xy - uView.xy) * px;
  vec3 col = vec3(1.);
  if (abs(p.x) < 3.4 && p.y > -9. && p.y < 9.) {
    const vec3 ink = vec3(0.), green = vec3(.043, .569, .4);
    vec2 desk = p - vec2(0., uLaptop.x);
    p = rot(uPose.z) * (p - uPose.xy);
    #define OVER(c, d, a) col = mix(col, c, clamp(.5 - (d) / px, 0., 1.) * (a))

    vec2 h = p;
    if (uHead.z > .001) {
      h = rot(uHead.y) * (p - vec2(0., uHead.x));
      OVER(green, ell(h - uCup[0].xy, uCup[0].zw), uHead.z);
      OVER(green, ell(h - uCup[1].xy, uCup[1].zw), uHead.z);
      vec2 b = h - vec2(0., uBand.x);
      float ring = max(abs(ell(b, uBand.yz)) - uBand.w * (.72 + .28 * clamp(b.y, 0., 1.)), -b.y - .02);
      OVER(green, ring, uHead.z);
    }

    float d[4];
    for (int i = 0; i < 4; i++) d[i] = mix(ell(p - uBar[i].xy, uBar[i].zw), cap(p - uBar[i].xy, uBar[i].zw), uRound);
    float body = smin(smin(d[0], d[1], uPose.w), smin(d[2], d[3], uPose.w), uPose.w);
    float glow = uGlow * smoothstep(.55, 0., length(desk - vec2(clamp(desk.x, -.6, .6), -.42)));
    OVER(mix(ink, vec3(.3, .4, .58), glow), body, 1.);

    for (int i = 0; i < 2; i++) {
      vec4 e = uEye[i];
      if (e.w < .004) continue;
      vec2 q = p - e.xy;
      float s = cap(q, e.zw);
      vec2 g = vec2(q.x * .128 / max(e.z, .04), q.y);
      s = mix(s, arc(g), uSmile);
      if (uMood.y > .01) s = mix(s, gesture(uMood.x, g / 1.22, i == 0 ? -1. : 1., (uEye[1].x - uEye[0].x) * .43) * 1.22, uMood.y);
      OVER(vec3(1.), max(s, body + .05), 1.);
    }

    if (uHead.z > .001) {
      if (uHead.w > .01) {
        OVER(green, curve(h, uBoomA.xy, uBoomA.zw, uBoomB) - .05, uHead.z * uFront.x);
        OVER(green, ell(rot(-.12) * (h - uBoomB), vec2(.2, .145) * uHead.w), uHead.z * uFront.x);
      }
      OVER(green, ell(h - uCup[0].xy, uCup[0].zw), uHead.z * uFront.x);
      OVER(green, ell(h - uCup[1].xy, uCup[1].zw), uHead.z * uFront.y);
    }

    if (uLaptop.x > -8.) {
      const vec3 silver = vec3(.83, .845, .87), shade = vec3(.66, .68, .715), coral = vec3(.976, .388, .247);
      float open = uLaptop.y;
      OVER(shade, box(desk - vec2(0., -1.31), vec2(1.24, .055), .05), 1.);
      OVER(ink, ell(desk - vec2(-1.02, -1.15 + uLaptop.z), vec2(.2, .15)), smoothstep(.5, .9, open));
      OVER(ink, ell(desk - vec2(1.02, -1.15 + uLaptop.w), vec2(.2, .15)), smoothstep(.5, .9, open));
      vec2 lid = desk - vec2(0., -1.27 + .42 * open);
      lid.x /= 1. + .05 * lid.y;
      float back = box(lid, vec2(.94, max(.42 * open, .03)), min(.11, max(.42 * open, .03)));
      OVER(mix(shade, silver, smoothstep(-.5, .3, lid.y)), back, 1.);
      OVER(vec3(.93, .94, .955), max(back, -(back + .022)), smoothstep(-.1, .4, lid.y));
      vec2 mark = vec2(lid.x, lid.y / max(open, .2));
      float x = smin(cap(rot(.785) * mark, vec2(.16, .052)), cap(rot(-.785) * mark, vec2(.16, .052)), .09);
      OVER(coral, max(x, back), smoothstep(.4, .9, open));
    }
  }
  gl_FragColor = vec4(col, 1.);
}
`;
const $ = (s) => document.querySelector(s);
const canvas = $("#face"), calm = matchMedia("(prefers-reduced-motion: reduce)");
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const rand = (a, b) => a + Math.random() * (b - a);

class Spring {
  constructor(x, f, z) { this.x = this.to = x; this.v = 0; this.tune(f, z); }
  tune(f, z) { const w = 2 * Math.PI * f; this.k = w * w; this.c = 2 * z * w; }
  step(dt) { this.v += ((this.to - this.x) * this.k - this.v * this.c) * dt; this.x += this.v * dt; }
}
const S = {
  x: new Spring(0, 1.1, .75), y: new Spring(0, 1.3, .6),
  yaw: new Spring(0, 1.5, .78), pitch: new Spring(0, 1.7, .62), roll: new Spring(0, 1.25, .6),
  lookX: new Spring(0, 4.2, .85), lookY: new Spring(0, 4.2, .85),
  squash: new Spring(0, 3.1, .38),
  eyes: new Spring(1, 4.6, .62), wide: new Spring(1, 3, .55), smile: new Spring(0, 3.6, .9),
  morph: new Spring(0, 1.9, .86),
  lift: new Spring(3.6, 2, .74), open: new Spring(1, 2.6, .5), tilt: new Spring(0, 1.8, .4), boom: new Spring(0, 2.2, .56),
  level: new Spring(0, 7, .9),
  mood: new Spring(0, 4.2, .82),
  laptop: new Spring(-3.6, 1.7, .72), lid: new Spring(0, 2.2, .62),
  left: new Spring(0, 7, .55), right: new Spring(0, 7, .55),
};
const OVAL = 1.06;
const bars = [0, 1, 2, 3].map((i) => ({
  x: new Spring(0, i === 0 || i === 3 ? 1.75 : 2.15, .7),
  w: new Spring(1, 2.3, .85),
  h: new Spring(OVAL, 4.4, .58),
}));
const springs = [...Object.values(S), ...bars.flatMap((b) => [b.x, b.w, b.h])];

const BAR = { w: .36, gap: .762, low: .44, high: 1.2 };
let away = 3.6, below = -3.6;
let state = "idle", clock = 0, queue = [];
const after = (s, fn) => queue.push({ at: clock + s * (calm.matches ? .4 : 1), fn });

const face = window.voiceFace = {
  setState,
  gesture,
  setLevel(v) { voice.real = clamp(+v || 0); voice.realAt = clock; },
  get state() { return state; },
  onstate: null,
};

function setState(next) {
  if (next === state || !["idle", "listening", "speaking", "working"].includes(next)) return;
  const wasBars = S.morph.to === 1, wasWorking = state === "working";
  state = next;
  queue = [];
  act.next = clock + .9;
  act.roll = 0;
  S.wide.to = 1;
  S.smile.to = 0;
  mood.want = 0;
  if (wasWorking) closeLaptop();
  canvas.setAttribute("aria-label", `Voice agent, ${next}`);

  bars.forEach((b) => b.w.tune(next === "speaking" ? 2.3 : 3.6, .85));

  if (next === "speaking") {
    const worn = S.lift.x < .6;
    S.boom.to = 0;
    S.eyes.to = 0;
    S.pitch.to = 0;
    S.squash.v -= worn ? 2.6 : 3.4;
    after(.06, () => { S.lift.tune(1.45, .9); S.lift.to = away; S.open.to = 1; if (worn) S.lift.v += 7; });
    after(worn ? .17 : .11, () => { S.morph.to = 1; bars.forEach((b) => (b.h.v += 3)); });
  } else {
    S.morph.to = 0;
    if (wasBars) after(.3, () => { S.eyes.to = 1; S.squash.v += 1.8; }); else S.eyes.to = 1;
    if (next === "listening") {
      const wait = wasBars ? .36 : 0;
      after(wait, () => { act.glance(.05, .3, .5); S.wide.to = 1.14; });
      after(wait + .14, () => { S.lift.tune(1.75, .8); S.lift.to = 0; S.tilt.v += 1.6; });
      after(wait + .42, () => { S.open.to = 0; S.wide.to = 1; });
      after(wait + .62, () => { S.boom.to = 1; S.smile.to = 1; });
      after(wait + 1.35, () => { S.smile.to = 0; });
    } else {
      S.boom.to = 0;
      after(.08, () => { S.open.to = 1; });
      after(.14, () => {
        if (S.lift.x < .6) { S.squash.v += 2; act.glance(0, .3, .55); }
        S.lift.tune(1.35, .95);
        S.lift.to = away;
      });
      if (next === "working") openLaptop(wasBars ? .45 : .1);
    }
  }
  face.onstate?.(next);
}

function openLaptop(wait) {
  act.next = clock + wait + 1.5;
  after(wait, () => { act.glance(.12, -.5, .75); S.squash.v += 2.2; });
  after(wait + .16, () => { S.laptop.tune(1.7, .72); S.laptop.to = 0; });
  after(wait + .5, () => { S.lid.to = 1; S.wide.to = 1.12; S.squash.v += 1.6; });
  after(wait + .95, () => { S.wide.to = 1; });
}
function closeLaptop() {
  S.lid.to = 0;
  S.left.to = S.right.to = 0;
  after(.14, () => { S.laptop.tune(1.5, .95); S.laptop.to = below; });
}

const GESTURES = {
  joy: { kind: 1, hold: 1.6, move() { hop(3); after(.42, () => hop(2.2)); } },
  curious: { kind: 3, hold: 1.7, move() { act.glance(.18, .2, 1.6); act.roll = -.2; S.squash.v -= 1.8; } },
  giggle: { kind: 6, hold: 1.6, move() { for (let i = 0; i < 6; i++) after(i * .15, () => { S.squash.v += 1.7; S.y.v += .8; }); } },
  wink: { kind: 11, hold: 1.4, move() { act.roll = .2; hop(1.6); } },
  hello: { kind: 7, hold: 2.1, move() { act.roll = .22; after(.95, () => (act.roll = -.22)); } },
  doubt: { kind: 8, hold: 1.9, move() { act.glance(.26, .04, 1.8); act.roll = -.12; } },
  calm: { kind: 2, hold: 2.3, move() { act.roll = .1; after(1.1, () => (act.roll = -.1)); } },
  dizzy: { kind: 5, hold: 1.6, move() { for (let i = 0; i < 6; i++) after(i * .13, () => { S.roll.v += i % 2 ? -2.6 : 2.6; S.x.v += i % 2 ? 1.6 : -1.6; }); } },
  meh: { kind: 9, hold: 1.9, move() { act.glance(0, -.16, 1.8); S.squash.v += 1.7; } },
  stare: { kind: 4, hold: 1.4, move() { S.squash.v -= 2.6; } },
  sleepy: { kind: 10, hold: 2.5, move() { act.glance(.04, -.5, 1.9); act.roll = .16; after(1.95, () => { hop(2.4); act.roll = 0; }); } },
};
const names = Object.keys(GESTURES);
const mood = { kind: 0, want: 0, until: 0, turn: 0 };

function hop(strength) { S.squash.v -= strength * .7; S.y.v += strength; }

function gesture(name = names[mood.turn++ % names.length]) {
  const chosen = GESTURES[name];
  if (!chosen || S.morph.to === 1) return;
  mood.want = chosen.kind;
  mood.until = clock + chosen.hold;
  act.next = mood.until + rand(.8, 2);
  act.roll = 0;
  act.until = 0;
  S.smile.to = 0;
  chosen.move();
}
function stepMood() {
  if (mood.want && clock > mood.until) { mood.want = 0; act.roll = 0; }
  if (mood.want === mood.kind) return;
  S.mood.to = 0;
  if (S.mood.x > .05) return;
  mood.kind = mood.want;
  S.mood.to = mood.kind ? 1 : 0;
}

const pointer = { x: 0, y: 0, seen: -9 };
const act = {
  next: 1.2, blinkAt: 2, blink: 9, twice: false, gx: 0, gy: 0, until: 0, roll: 0, typeUntil: 0, keyAt: 0, hand: false,
  glance(x, y, hold) { this.gx = x; this.gy = y; this.until = clock + hold; },
  idle() {
    if (Math.random() < .45) return gesture();
    const r = Math.random();
    if (r < .5) this.glance(rand(-.42, .42), rand(-.16, .26), rand(.7, 1.8));
    else if (r < .68) { const s = Math.random() < .5 ? -1 : 1; this.glance(.36 * s, .14, 1.6); this.roll = -.2 * s; after(1.5, () => (this.roll = 0)); }
    else if (r < .82) { this.glance(-.42, .05, .6); after(.62, () => this.glance(.42, .05, .8)); }
    else if (r < .92) { this.glance(0, .26, .8); S.squash.v -= 1.9; after(.13, () => { S.y.v += 2.3; S.wide.to = 1.16; }); after(.7, () => (S.wide.to = 1)); }
    else { S.smile.to = 1; after(1, () => (S.smile.to = 0)); }
    this.next = clock + rand(1.3, 2.9);
  },
  listen() {
    const r = Math.random();
    if (r < .42) this.nod(Math.random() < .5 ? 2 : 1);
    else if (r < .66) { this.roll = rand(-.16, .1); this.glance(rand(-.06, .1), rand(-.04, .1), 1.4); }
    else if (r < .85) this.glance(rand(.1, .2), rand(.14, .22), rand(.7, 1.2));
    else { S.smile.to = 1; this.nod(1); after(.9, () => (S.smile.to = 0)); }
    this.next = clock + rand(1.1, 2.3);
  },
  work() {
    const r = Math.random();
    if (r < .72) { this.typeUntil = clock + rand(1.4, 3.2); this.next = this.typeUntil + rand(.25, .7); }
    else if (r < .9) { this.glance(rand(-.3, .3), .55, 1.1); this.roll = rand(-.12, .12); after(1.1, () => (this.roll = 0)); this.next = clock + 1.5; }
    else gesture(["joy", "doubt", "curious"][Math.floor(rand(0, 3))]);
  },
  type() {
    if (clock > this.typeUntil || clock < this.keyAt) return;
    this.keyAt = clock + rand(.07, .15);
    this.hand = !this.hand;
    (this.hand ? S.left : S.right).v += 3.4;
    S.y.v -= .16;
  },
  nod(n) { for (let i = 0; i < n; i++) after(i * .34, () => { S.pitch.v -= 2.7; S.y.v -= .75; }); },
};

const voice = { on: false, until: 0, syllable: 0, peak: 0, start: 0, len: .2, real: 0, realAt: -9 };
function fakeLevel() {
  if (clock > voice.until) {
    voice.on = !voice.on;
    voice.until = clock + (voice.on ? rand(1.3, 2.9) : rand(.22, .5));
    if (!voice.on && state === "listening" && Math.random() < .55) act.nod(1);
  }
  if (clock > voice.syllable) { voice.start = clock; voice.len = rand(.13, .27); voice.syllable = clock + voice.len; voice.peak = rand(.45, 1); }
  return voice.on ? voice.peak * Math.pow(Math.sin(Math.PI * clamp((clock - voice.start) / voice.len)), .7) : 0;
}
const trail = new Float32Array(240);
let head = 0;

const DT = 1 / 240;
function step() {
  clock += DT;
  for (let i = 0; i < queue.length; i++) if (queue[i].at <= clock) queue.splice(i--, 1)[0].fn();

  const quiet = calm.matches, talking = state === "speaking", hearing = state === "listening", working = state === "working";
  const raw = clock - voice.realAt < .25 ? voice.real : talking || hearing ? fakeLevel() : 0;
  S.level.to = raw;
  const level = Math.max(0, S.level.x);
  trail[head = (head + 1) % 240] = level;

  if (!quiet && clock > act.next && S.morph.x < .1 && !queue.length) state === "idle" ? act.idle() : hearing ? act.listen() : working && act.work();
  if (working && !quiet) act.type();
  stepMood();

  const watching = clock - pointer.seen < 2.4 && !working && !mood.want && !(hearing && S.lift.x > .4);
  let gx = 0, gy = 0;
  if (watching) { gx = pointer.x * (hearing ? .22 : .5); gy = pointer.y * (hearing ? .18 : .34); }
  else if (clock < act.until) { gx = act.gx; gy = act.gy; }
  else if (working && S.lid.to) { gx = clock < act.typeUntil && !quiet ? mix(-.24, .24, (clock * .62) % 1) : 0; gy = -.12; }
  S.lookX.to = gx;
  S.lookY.to = gy;
  const slow = quiet ? 0 : 1;
  S.yaw.to = talking ? 0 : gx * .62 + (hearing ? .43 : 0);
  S.pitch.to = talking ? 0 : gy * .55 + (hearing ? -.02 : 0);
  S.roll.to = talking ? 0 : (watching ? -gx * .16 : act.roll) + (hearing ? -.12 + slow * .045 * Math.sin(clock * 1.15) : slow * .03 * Math.sin(clock * .8));
  S.x.to = talking ? 0 : gx * .2;
  S.y.to = talking ? 0 : gy * .16 + slow * .035 * Math.sin(clock * 1.7) + (hearing ? level * .05 * slow : 0) + (working ? .1 : 0);

  if (clock > act.blinkAt) { act.blink = 0; act.twice = !act.twice && Math.random() < .22; act.blinkAt = clock + (act.twice ? .24 : rand(1.9, 4.6)); }
  act.blink += DT;

  const before = S.lift.x;
  for (const s of springs) s.step(DT);
  if (before > .02 && S.lift.x <= .02 && S.lift.v < -1) { S.squash.v += Math.min(3.4, -S.lift.v * .55); S.y.v -= .9; S.tilt.v -= 1.2; }

  const m = clamp(S.morph.x), spread = S.morph.to === 1;
  const apart = clamp((bars[3].x.x - bars[2].x.x) / BAR.gap);
  bars.forEach((b, i) => {
    b.x.to = spread ? (i - 1.5) * BAR.gap : 0;
    b.w.to = spread ? BAR.w : mix(1, BAR.w, apart);
    if (spread) {
      const lag = [0, 17, 34, 51][i], heard = trail[(head - lag + 240) % 240];
      const ripple = .05 + .05 * Math.sin(clock * 3.4 - i * .95), ready = smooth(.8, 1, m);
      b.h.to = BAR.low + ripple * slow * ready + ready * heard * (BAR.high - BAR.low) * [.72, 1, .9, .78][i] * (quiet ? .5 : 1);
    } else b.h.to = mix(OVAL, .72, apart);
  });
}

const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "high-performance" });
let U = null;
function setup() {
  const make = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const prog = gl.createProgram();
  gl.attachShader(prog, make(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }"));
  gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FRAG));
  gl.bindAttribLocation(prog, 0, "a");
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  U = {};
  for (const n of ["uView", "uPose", "uBar", "uRound", "uEye", "uSmile", "uCup", "uFront", "uBand", "uHead", "uBoomA", "uBoomB", "uMood", "uLaptop", "uGlow"]) U[n] = gl.getUniformLocation(prog, n);
}

const view = { w: 1, h: 1, cx: 0, cy: 0, r: 100, dpr: 1 };
function resize() {
  view.w = innerWidth; view.h = innerHeight;
  view.dpr = Math.min(devicePixelRatio || 1, 2.5);
  canvas.width = Math.round(view.w * view.dpr);
  canvas.height = Math.round(view.h * view.dpr);
  view.r = Math.min(view.w / 4.3, view.h / +(canvas.dataset.fit || 5.4), 132);
  view.cx = view.w / 2;
  view.cy = view.h * +(canvas.dataset.cy || .45);
  const parked = S.lift.to === away;
  away = view.cy / view.r + 1;
  if (parked) S.lift.to = away;
  const stowed = S.laptop.to === below;
  below = -(view.h - view.cy) / view.r - .5;
  if (stowed) S.laptop.to = below;
}

const barData = new Float32Array(16), eyeData = new Float32Array(8), cupData = new Float32Array(8);
function draw() {
  const m = clamp(S.morph.x), rx = 1 + S.squash.x * .5, ry = 1 - S.squash.x * .5;
  const breathe = calm.matches ? 0 : .012 * Math.sin(clock * 1.7) * (1 - m);
  const hear = state === "listening" ? S.level.x * .035 : 0;

  const apart = clamp(Math.abs(bars[3].x.x - bars[2].x.x) / BAR.gap);
  const goo = .62 * Math.pow(clamp(4 * apart * (1 - apart)), .8);
  const slim = goo * .5 * (1 - apart) * (1 - apart);
  bars.forEach((b, i) => barData.set([
    b.x.x, 0,
    Math.max(.05, (b.w.x + hear * (1 - m)) * mix(rx, 1, m) - slim),
    Math.max(.05, (b.h.x + breathe + hear * (1 - m)) * mix(ry, 1, m) - slim),
  ], i * 4));

  const t = act.blink, lid = t < .07 ? 1 - t / .07 : t < .1 ? 0 : t < .24 ? (t - .1) / .14 : 1;
  const openEye = Math.max(0, S.eyes.x) * mix(.07, 1, lid * lid * (3 - 2 * lid)) * smooth(.34, .1, m);
  const worn = 1 - smooth(0, 1, S.lift.x);
  [-1, 1].forEach((side, i) => {
    const az = side * (.315 + .055 * clamp(S.mood.x)) + S.yaw.x + S.lookX.x * .55, el = .07 + S.pitch.x + S.lookY.x * .5;
    eyeData.set([
      Math.sin(az) * Math.cos(el) * rx, Math.sin(el) * 1.03 * ry,
      .128 * Math.max(.3, Math.cos(az)) * Math.sqrt(S.wide.x),
      mix(.235, .2, worn) * Math.cos(el) * S.wide.x * openEye,
    ], i * 4);
  });

  const yaw = S.yaw.x, c = Math.cos(yaw), s = Math.sin(yaw), out = 1.055 * rx * (1 + .3 * S.open.x);
  const puff = 1 + hear * 2.4;
  const at = (x, y, z) => [(x * c + z * s) * rx, y * ry];
  [-1, 1].forEach((side, i) => cupData.set([side * out * c, -.02 + .1 * side * s, (.175 * c + .3 * Math.abs(s)) * puff, .475 * puff * mix(1, .9, i * Math.abs(s))], i * 4));
  const boom = S.boom.x, cup = [cupData[0], cupData[1]], parked = [cup[0] - .02, cup[1] + .1];
  const start = at(-1.03, -.24, .1), ctrl = at(-1, -.56, .4), tip = at(-.66, -.46, .74);
  const lerp2 = (a, b, k) => [mix(a[0], b[0], k), mix(a[1], b[1], k)];
  const A = lerp2(cup, start, clamp(boom)), B = lerp2(parked, ctrl, boom), T = lerp2(parked, tip, boom);

  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.uniform3f(U.uView, view.cx * view.dpr, (view.h - view.cy) * view.dpr, view.r * view.dpr);
  gl.uniform4f(U.uPose, S.x.x, S.y.x - S.squash.x * .28 * (1 - m), S.roll.x, goo);
  gl.uniform4fv(U.uBar, barData);
  gl.uniform1f(U.uRound, smooth(.02, .5, m));
  gl.uniform4fv(U.uEye, eyeData);
  gl.uniform1f(U.uSmile, clamp(S.smile.x));
  gl.uniform4fv(U.uCup, cupData);
  gl.uniform2f(U.uFront, smooth(-.05, .2, s), smooth(-.05, .2, -s));
  gl.uniform4f(U.uBand, 0, out * c, 1.22 * ry + .05 * S.open.x, .092);
  gl.uniform4f(U.uHead, S.lift.x, S.tilt.x * .35, S.lift.x < away - .15 ? 1 : 0, clamp(boom, 0, 1.3));
  gl.uniform4f(U.uBoomA, A[0], A[1], B[0], B[1]);
  gl.uniform2f(U.uBoomB, T[0], T[1]);
  gl.uniform2f(U.uMood, mood.kind, clamp(S.mood.x));
  gl.uniform4f(U.uLaptop, S.laptop.x < below + .1 ? -9 : S.laptop.x, clamp(S.lid.x, 0, 1.12), S.left.x, S.right.x);
  gl.uniform1f(U.uGlow, clamp(S.lid.x) * (.5 + (calm.matches ? 0 : .06 * Math.sin(clock * 2.3))));
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}

let last = 0, debt = 0;
function frame(t) {
  requestAnimationFrame(frame);
  debt += Math.min(.05, (t - last) / 1000 || 0);
  last = t;
  while (debt >= DT) { step(); debt -= DT; }
  draw();
}

addEventListener("pointermove", (e) => {
  const dx = (e.clientX - view.cx) / view.r, dy = (view.cy - e.clientY) / view.r, d = Math.hypot(dx, dy) || 1, pull = d / (d + 1.6) * 1.35;
  pointer.x = dx / d * pull; pointer.y = dy / d * pull; pointer.seen = clock;
});
canvas.addEventListener("click", (e) => {
  const x = (e.clientX - view.cx) / view.r - S.x.x, y = (view.cy - e.clientY) / view.r - S.y.x;
  if (Math.hypot(x, y) < 1.25) gesture();
});
addEventListener("resize", resize);

if (!gl) { canvas.insertAdjacentHTML("afterend", '<p class="nogl">The face needs WebGL. Turn on hardware acceleration in your browser settings and reload.</p>'); canvas.hidden = true; return; }
canvas.addEventListener("webglcontextlost", (e) => e.preventDefault());
canvas.addEventListener("webglcontextrestored", setup);
setup();
resize();
S.lift.x = away;
S.laptop.x = below;
requestAnimationFrame(frame);
})();
