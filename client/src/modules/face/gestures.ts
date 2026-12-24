/** The eleven gestures. `kind` is the eye shape the shader draws, `hold` is how many seconds it stays. */
import type { Body } from "./body";
import { random } from "./motion";

type Gesture = { kind: number; hold: number; move: (body: Body) => void };

const GESTURES = {
  joy: {
    kind: 1,
    hold: 1.6,
    move(body) {
      body.hop(3);
      body.after(0.42, () => body.hop(2.2));
    },
  },
  curious: {
    kind: 3,
    hold: 1.7,
    move(body) {
      body.look(0.18, 0.2, 1.6);
      body.lean = -0.2;
      body.springs.squash.v -= 1.8;
    },
  },
  giggle: {
    kind: 6,
    hold: 1.6,
    move(body) {
      for (let i = 0; i < 6; i++) {
        body.after(i * 0.15, () => {
          body.springs.squash.v += 1.7;
          body.springs.y.v += 0.8;
        });
      }
    },
  },
  wink: {
    kind: 11,
    hold: 1.4,
    move(body) {
      body.lean = 0.2;
      body.hop(1.6);
    },
  },
  hello: {
    kind: 7,
    hold: 2.1,
    move(body) {
      body.lean = 0.22;
      body.after(0.95, () => {
        body.lean = -0.22;
      });
    },
  },
  doubt: {
    kind: 8,
    hold: 1.9,
    move(body) {
      body.look(0.26, 0.04, 1.8);
      body.lean = -0.12;
    },
  },
  calm: {
    kind: 2,
    hold: 2.3,
    move(body) {
      body.lean = 0.1;
      body.after(1.1, () => {
        body.lean = -0.1;
      });
    },
  },
  dizzy: {
    kind: 5,
    hold: 1.6,
    move(body) {
      for (let i = 0; i < 6; i++) {
        const side = i % 2 ? 1 : -1;
        body.after(i * 0.13, () => {
          body.springs.roll.v -= side * 2.6;
          body.springs.x.v += side * 1.6;
        });
      }
    },
  },
  meh: {
    kind: 9,
    hold: 1.9,
    move(body) {
      body.look(0, -0.16, 1.8);
      body.springs.squash.v += 1.7;
    },
  },
  stare: {
    kind: 4,
    hold: 1.4,
    move(body) {
      body.springs.squash.v -= 2.6;
    },
  },
  sleepy: {
    kind: 10,
    hold: 2.5,
    move(body) {
      body.look(0.04, -0.5, 1.9);
      body.lean = 0.16;
      body.after(1.95, () => {
        body.hop(2.4);
        body.lean = 0;
      });
    },
  },
} satisfies Record<string, Gesture>;

export type GestureName = keyof typeof GESTURES;

const NAMES = Object.keys(GESTURES) as GestureName[];
let last: GestureName = "hello";

export const idlePause = () => random(10, 20);

export function nextGesture() {
  const others = NAMES.filter((name) => name !== last);
  last = others[Math.floor(Math.random() * others.length)];
  return last;
}

export function playGesture(body: Body, name: GestureName) {
  if (body.springs.morph.to === 1) return;
  const { kind, hold, move } = GESTURES[name];
  body.mood.want = kind;
  body.mood.until = body.clock + hold;
  body.nextMove =
    body.clock + (body.mode === "idle" ? idlePause() : hold + random(0.8, 2));
  body.lean = 0;
  body.gaze.until = 0;
  body.springs.smile.to = 0;
  move(body);
}

export function stepGesture(body: Body) {
  const { mood, springs } = body;
  if (mood.want && body.clock > mood.until) {
    mood.want = 0;
    body.lean = 0;
  }
  if (mood.want === mood.kind) return;
  springs.mood.to = 0;
  if (springs.mood.x > 0.05) return;
  mood.kind = mood.want;
  springs.mood.to = mood.kind ? 1 : 0;
}
