/** Hands the position of every part to the shader, which draws the picture. */
import { BAR, type Body } from "./body";
import { clamp, mix, smooth } from "./motion";
import { FACE, WHOLE_CANVAS } from "./shader";

export type View = { x: number; y: number; height: number; size: number };

type Point = [number, number];

const between = (a: Point, b: Point, t: number): Point => [
  mix(a[0], b[0], t),
  mix(a[1], b[1], t),
];

export class Painter {
  private program: WebGLProgram;
  private places = new Map<string, WebGLUniformLocation | null>();

  constructor(private gl: WebGLRenderingContext) {
    this.program = gl.createProgram();
    this.addShader(gl.VERTEX_SHADER, WHOLE_CANVAS);
    this.addShader(gl.FRAGMENT_SHADER, FACE);
    gl.bindAttribLocation(this.program, 0, "a");
    gl.linkProgram(this.program);
    gl.useProgram(this.program);

    const oneBigTriangle = new Float32Array([-1, -1, 3, -1, -1, 3]);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, oneBigTriangle, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  }

  draw(body: Body, view: View, pixels: number) {
    const { gl } = this;
    const { squash } = body.springs;
    const stretch: Point = [1 + squash.x * 0.5, 1 - squash.x * 0.5];

    gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    this.set(
      "uView",
      view.x * pixels,
      (view.height - view.y) * pixels,
      view.size * pixels,
    );
    this.drawBody(body, stretch);
    this.drawEyes(body, stretch);
    this.drawHeadset(body, stretch);
    this.drawLaptop(body);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  private drawBody(body: Body, [wide, tall]: Point) {
    const { springs: s, bars } = body;
    const split = clamp(s.morph.x);
    const apart = clamp(Math.abs(bars[3].x.x - bars[2].x.x) / BAR.gap);
    const melt = 0.62 * clamp(4 * apart * (1 - apart)) ** 0.8;
    const slim = melt * 0.5 * (1 - apart) ** 2;
    const breath = body.calm ? 0 : 0.012 * Math.sin(body.clock * 1.7);
    const grow = this.hearing(body) * (1 - split);

    const size = (value: number, stretch: number) =>
      Math.max(0.05, value * mix(stretch, 1, split) - slim);

    this.setMany(
      "uBar",
      bars.flatMap((bar) => [
        bar.x.x,
        0,
        size(bar.width.x + grow, wide),
        size(bar.height.x + grow + breath * (1 - split), tall),
      ]),
    );
    this.set("uRound", smooth(0.02, 0.5, split));
    const y = s.y.x - s.squash.x * 0.28 * (1 - split);
    this.set("uPose", s.x.x, y, s.roll.x, melt);
  }

  private drawEyes(body: Body, [wide, tall]: Point) {
    const { springs: s, blink, mood } = body;
    const hidden = smooth(0.34, 0.1, clamp(s.morph.x));
    const open =
      Math.max(0, s.eyes.x) * mix(0.07, 1, eyelid(blink.age)) * hidden;
    const worn = 1 - smooth(0, 1, s.headset.x);
    const up = 0.07 + s.pitch.x + s.lookY.x * 0.5;

    const eyes = [-1, 1].flatMap((side) => {
      const spread = 0.315 + 0.055 * clamp(s.mood.x);
      const turn = side * spread + s.yaw.x + s.lookX.x * 0.55;
      return [
        Math.sin(turn) * Math.cos(up) * wide,
        Math.sin(up) * 1.03 * tall,
        0.128 * Math.max(0.3, Math.cos(turn)) * Math.sqrt(s.wide.x),
        mix(0.235, 0.2, worn) * Math.cos(up) * s.wide.x * open,
      ];
    });
    this.setMany("uEye", eyes);
    this.set("uSmile", clamp(s.smile.x));
    this.set("uMood", mood.kind, clamp(s.mood.x));
  }

  private drawHeadset(body: Body, [wide, tall]: Point) {
    const { springs: s, above } = body;
    const cos = Math.cos(s.yaw.x);
    const sin = Math.sin(s.yaw.x);
    const side = Math.abs(sin);
    const out = 1.055 * wide * (1 + 0.3 * s.headsetOpen.x);
    const puff = 1 + this.hearing(body) * 2.4;

    const cup = (which: number, far: number) => [
      which * out * cos,
      0.1 * which * sin - 0.02,
      (0.175 * cos + 0.3 * side) * puff,
      0.475 * puff * mix(1, 0.9, far * side),
    ];
    const left = cup(-1, 0);
    this.setMany("uCup", [...left, ...cup(1, 1)]);
    this.set("uFront", smooth(-0.05, 0.2, sin), smooth(-0.05, 0.2, -sin));
    this.set(
      "uBand",
      0,
      out * cos,
      1.22 * tall + 0.05 * s.headsetOpen.x,
      0.092,
    );

    const arm = s.microphone.x;
    const visible = s.headset.x < above - 0.15 ? 1 : 0;
    this.set(
      "uHead",
      s.headset.x,
      s.headsetTilt.x * 0.35,
      visible,
      clamp(arm, 0, 1.3),
    );

    const at = (x: number, y: number, z: number): Point => [
      (x * cos + z * sin) * wide,
      y * tall,
    ];
    const hinge: Point = [left[0], left[1]];
    const folded: Point = [left[0] - 0.02, left[1] + 0.1];
    const start = between(hinge, at(-1.03, -0.24, 0.1), clamp(arm));
    const bend = between(folded, at(-1, -0.56, 0.4), arm);
    const tip = between(folded, at(-0.66, -0.46, 0.74), arm);
    this.set("uBoomA", ...start, ...bend);
    this.set("uBoomB", ...tip);
  }

  private drawLaptop({ springs: s, below, calm, clock }: Body) {
    const away = s.laptop.x < below + 0.1;
    const flicker = calm ? 0 : 0.06 * Math.sin(clock * 2.3);
    this.set(
      "uLaptop",
      away ? -9 : s.laptop.x,
      clamp(s.lid.x, 0, 1.12),
      s.leftHand.x,
      s.rightHand.x,
    );
    this.set("uGlow", clamp(s.lid.x) * (0.5 + flicker));
  }

  private hearing({ mode, springs }: Body) {
    return mode === "listening" ? springs.level.x * 0.035 : 0;
  }

  private addShader(type: number, source: string) {
    const { gl } = this;
    const shader = gl.createShader(type);
    if (!shader) return;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      console.error(gl.getShaderInfoLog(shader));
    }
    gl.attachShader(this.program, shader);
  }

  private place(name: string) {
    if (!this.places.has(name)) {
      this.places.set(name, this.gl.getUniformLocation(this.program, name));
    }
    return this.places.get(name) ?? null;
  }

  private set(name: string, ...v: number[]) {
    const { gl } = this;
    const place = this.place(name);
    if (v.length === 1) gl.uniform1f(place, v[0]);
    if (v.length === 2) gl.uniform2f(place, v[0], v[1]);
    if (v.length === 3) gl.uniform3f(place, v[0], v[1], v[2]);
    if (v.length === 4) gl.uniform4f(place, v[0], v[1], v[2], v[3]);
  }

  private setMany(name: string, values: number[]) {
    this.gl.uniform4fv(this.place(name), values);
  }
}

function eyelid(age: number) {
  if (age < 0.07) return smooth(0, 1, 1 - age / 0.07);
  if (age < 0.1) return 0;
  return smooth(0.1, 0.24, age);
}
