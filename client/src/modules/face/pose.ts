/** Works out where every part should be at this moment, then lets the springs move there. */
import { BAR, type Body, ROUND } from "./body";
import { clamp, mix, smooth } from "./motion";

export type Pointer = { x: number; y: number; seen: number };

const HISTORY = 240;

export class Pose {
  private heard = new Float32Array(HISTORY);
  private now = 0;

  constructor(
    private body: Body,
    private pointer: Pointer,
  ) {}

  step(dt: number, loudness: number) {
    this.rememberLoudness(loudness);
    this.aim();
    this.moveSprings(dt);
    this.shapeBars();
  }

  private rememberLoudness(loudness: number) {
    const { level } = this.body.springs;
    level.to = loudness;
    this.now = (this.now + 1) % HISTORY;
    this.heard[this.now] = Math.max(0, level.x);
  }

  private aim() {
    const { springs, mode, clock, calm, lean } = this.body;
    const listening = mode === "listening";
    const sway = calm ? 0 : 1;
    const { x, y, watching } = this.lookingAt();

    springs.lookX.to = x;
    springs.lookY.to = y;

    if (mode === "speaking") {
      springs.yaw.to = 0;
      springs.pitch.to = 0;
      springs.roll.to = 0;
      springs.x.to = 0;
      springs.y.to = 0;
      return;
    }

    const tilt = watching ? -x * 0.16 : lean;
    const float = sway * 0.035 * Math.sin(clock * 1.7);
    springs.yaw.to = x * 0.62 + (listening ? 0.43 : 0);
    springs.pitch.to = y * 0.55 - (listening ? 0.02 : 0);
    springs.roll.to =
      tilt +
      (listening
        ? sway * 0.045 * Math.sin(clock * 1.15) - 0.12
        : sway * 0.03 * Math.sin(clock * 0.8));
    springs.x.to = x * 0.2;
    springs.y.to =
      y * 0.16 +
      float +
      (listening ? springs.level.x * 0.05 * sway : 0) +
      (mode === "working" ? 0.1 : 0);
  }

  private lookingAt() {
    const { mode, clock, gaze, mood, springs, typing, calm } = this.body;
    const listening = mode === "listening";
    const watching =
      clock - this.pointer.seen < 2.4 &&
      mode !== "working" &&
      !mood.want &&
      !(listening && springs.headset.x > 0.4);

    if (watching) {
      return {
        x: this.pointer.x * (listening ? 0.22 : 0.5),
        y: this.pointer.y * (listening ? 0.18 : 0.34),
        watching,
      };
    }
    if (clock < gaze.until) return { x: gaze.x, y: gaze.y, watching };
    if (mode === "working" && springs.lid.to) {
      const reading = clock < typing.until && !calm;
      const x = reading ? mix(-0.24, 0.24, (clock * 0.62) % 1) : 0;
      return { x, y: -0.12, watching };
    }
    return { x: 0, y: 0, watching };
  }

  private moveSprings(dt: number) {
    const { headset, headsetTilt, squash, y } = this.body.springs;
    const before = headset.x;
    this.body.move(dt);
    const landed = before > 0.02 && headset.x <= 0.02 && headset.v < -1;
    if (landed) {
      squash.v += Math.min(3.4, -headset.v * 0.55);
      y.v -= 0.9;
      headsetTilt.v -= 1.2;
    }
  }

  private shapeBars() {
    const { bars, springs, clock, calm } = this.body;
    const talking = springs.morph.to === 1;
    const apart = clamp((bars[3].x.x - bars[2].x.x) / BAR.gap);
    const ready = smooth(0.8, 1, clamp(springs.morph.x));
    const share = [0.72, 1, 0.9, 0.78];

    bars.forEach((bar, i) => {
      if (!talking) {
        bar.x.to = 0;
        bar.width.to = mix(1, BAR.width, apart);
        bar.height.to = mix(ROUND, 0.72, apart);
        return;
      }
      const heard = this.heard[(this.now - i * 17 + HISTORY) % HISTORY];
      const ripple = calm ? 0 : 0.05 + 0.05 * Math.sin(clock * 3.4 - i * 0.95);
      const voice = heard * (BAR.high - BAR.low) * share[i] * (calm ? 0.5 : 1);
      bar.x.to = (i - 1.5) * BAR.gap;
      bar.width.to = BAR.width;
      bar.height.to = BAR.low + ready * (ripple + voice);
    });
  }
}
