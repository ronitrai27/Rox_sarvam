/** Everything that can move on the face, and the small moves the rest is built from: look, hop, nod. */
import { Spring } from "./motion";

export type Mode = "idle" | "listening" | "speaking" | "working";

export const ROUND = 1.06;
export const BAR = { width: 0.36, gap: 0.762, low: 0.44, high: 1.2 };

const createSprings = () => ({
  x: new Spring(0, 1.1, 0.75),
  y: new Spring(0, 1.3, 0.6),
  yaw: new Spring(0, 1.5, 0.78),
  pitch: new Spring(0, 1.7, 0.62),
  roll: new Spring(0, 1.25, 0.6),
  lookX: new Spring(0, 4.2, 0.85),
  lookY: new Spring(0, 4.2, 0.85),
  squash: new Spring(0, 3.1, 0.38),
  eyes: new Spring(1, 4.6, 0.62),
  wide: new Spring(1, 3, 0.55),
  smile: new Spring(0, 3.6, 0.9),
  mood: new Spring(0, 4.2, 0.82),
  morph: new Spring(0, 1.9, 0.86),
  level: new Spring(0, 7, 0.9),
  headset: new Spring(3.6, 2, 0.74),
  headsetOpen: new Spring(1, 2.6, 0.5),
  headsetTilt: new Spring(0, 1.8, 0.4),
  microphone: new Spring(0, 2.2, 0.56),
  laptop: new Spring(-3.6, 1.7, 0.72),
  lid: new Spring(0, 2.2, 0.62),
  leftHand: new Spring(0, 7, 0.55),
  rightHand: new Spring(0, 7, 0.55),
});

const createBars = () =>
  [0, 1, 2, 3].map((i) => ({
    x: new Spring(0, i === 0 || i === 3 ? 1.75 : 2.15, 0.7),
    width: new Spring(1, 2.3, 0.85),
    height: new Spring(ROUND, 4.4, 0.58),
  }));

export class Body {
  clock = 0;
  mode: Mode = "idle";
  above = 3.6;
  below = -3.6;
  springs = createSprings();
  bars = createBars();
  gaze = { x: 0, y: 0, until: 0 };
  lean = 0;
  nextMove = 1.2;
  mood = { kind: 0, want: 0, until: 0 };
  blink = { age: 9, next: 2, twice: false };
  typing = { until: 0, nextKey: 0, leftHand: false };

  private plans: { at: number; run: () => void }[] = [];
  private all = [
    ...Object.values(this.springs),
    ...this.bars.flatMap((bar) => [bar.x, bar.width, bar.height]),
  ];

  constructor(private reducedMotion: MediaQueryList) {}

  get calm() {
    return this.reducedMotion.matches;
  }

  get busy() {
    return this.plans.length > 0;
  }

  after(seconds: number, run: () => void) {
    this.plans.push({ at: this.clock + seconds * (this.calm ? 0.4 : 1), run });
  }

  forgetPlans() {
    this.plans = [];
  }

  runPlans() {
    const due = this.plans.filter((plan) => plan.at <= this.clock);
    if (!due.length) return;
    this.plans = this.plans.filter((plan) => plan.at > this.clock);
    for (const plan of due) plan.run();
  }

  move(dt: number) {
    for (const spring of this.all) spring.step(dt);
  }

  look(x: number, y: number, seconds: number) {
    this.gaze = { x, y, until: this.clock + seconds };
  }

  hop(strength: number) {
    this.springs.squash.v -= strength * 0.7;
    this.springs.y.v += strength;
  }

  nod(times: number) {
    for (let i = 0; i < times; i++) {
      this.after(i * 0.34, () => {
        this.springs.pitch.v -= 2.7;
        this.springs.y.v -= 0.75;
      });
    }
  }
}
