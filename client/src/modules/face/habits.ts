/** What the face does by itself: looks around when idle, nods when listening, types when working, and blinks. */
import type { Body } from "./body";
import { nextGesture, playGesture } from "./gestures";
import { random } from "./motion";

export function stepHabits(body: Body) {
  const free = body.springs.morph.x < 0.1 && !body.busy;
  if (body.clock > body.nextMove && free) {
    if (body.mode === "idle") idle(body);
    if (body.mode === "listening") listen(body);
    if (body.mode === "working") work(body);
  }
  if (body.mode === "working") pressKeys(body);
}

export function stepBlink({ blink, clock }: Body, dt: number) {
  if (clock > blink.next) {
    blink.age = 0;
    blink.twice = !blink.twice && Math.random() < 0.22;
    blink.next = clock + (blink.twice ? 0.24 : random(1.9, 4.6));
  }
  blink.age += dt;
}

function smile(body: Body) {
  body.springs.smile.to = 1;
  body.after(1, () => {
    body.springs.smile.to = 0;
  });
}

function idle(body: Body) {
  if (Math.random() < 0.45) {
    playGesture(body, nextGesture());
    return;
  }
  const dice = Math.random();
  if (dice < 0.6) {
    body.look(random(-0.42, 0.42), random(-0.16, 0.26), random(0.7, 1.8));
  } else if (dice < 0.75) {
    const side = Math.random() < 0.5 ? -1 : 1;
    body.look(0.36 * side, 0.14, 1.6);
    body.lean = -0.2 * side;
    body.after(1.5, () => {
      body.lean = 0;
    });
  } else if (dice < 0.9) {
    body.look(-0.42, 0.05, 0.6);
    body.after(0.62, () => body.look(0.42, 0.05, 0.8));
  } else {
    smile(body);
  }
  body.nextMove = body.clock + random(1.3, 2.9);
}

function listen(body: Body) {
  const dice = Math.random();
  if (dice < 0.42) {
    body.nod(Math.random() < 0.5 ? 2 : 1);
  } else if (dice < 0.66) {
    body.lean = random(-0.16, 0.1);
    body.look(random(-0.06, 0.1), random(-0.04, 0.1), 1.4);
  } else if (dice < 0.85) {
    body.look(random(0.1, 0.2), random(0.14, 0.22), random(0.7, 1.2));
  } else {
    smile(body);
    body.nod(1);
  }
  body.nextMove = body.clock + random(1.1, 2.3);
}

function work(body: Body) {
  const dice = Math.random();
  if (dice < 0.72) {
    body.typing.until = body.clock + random(1.4, 3.2);
    body.nextMove = body.typing.until + random(0.25, 0.7);
  } else if (dice < 0.9) {
    body.look(random(-0.3, 0.3), 0.55, 1.1);
    body.lean = random(-0.12, 0.12);
    body.after(1.1, () => {
      body.lean = 0;
    });
    body.nextMove = body.clock + 1.5;
  } else {
    playGesture(body, dice < 0.95 ? "joy" : "curious");
  }
}

function pressKeys({ clock, typing, springs }: Body) {
  if (clock > typing.until || clock < typing.nextKey) return;
  typing.nextKey = clock + random(0.07, 0.15);
  typing.leftHand = !typing.leftHand;
  (typing.leftHand ? springs.leftHand : springs.rightHand).v += 3.4;
  springs.y.v -= 0.16;
}
