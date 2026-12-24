/** How the face changes from one mode to another: the headset drops on, the body splits into voice bars, the laptop opens. */
import type { Body, Mode } from "./body";
import { idlePause } from "./gestures";

export function changeMode(body: Body, next: Mode) {
  if (next === body.mode) return;
  const { springs, bars } = body;
  const wasBars = springs.morph.to === 1;
  const wasWorking = body.mode === "working";

  body.mode = next;
  body.forgetPlans();
  body.nextMove = body.clock + (next === "idle" ? idlePause() : 0.9);
  body.lean = 0;
  body.mood.want = 0;
  springs.wide.to = 1;
  springs.smile.to = 0;
  if (wasWorking) closeLaptop(body);
  for (const bar of bars) bar.width.tune(next === "speaking" ? 2.3 : 3.6, 0.85);

  if (next === "speaking") {
    becomeBars(body);
    return;
  }

  springs.morph.to = 0;
  if (wasBars) {
    body.after(0.3, () => {
      springs.eyes.to = 1;
      springs.squash.v += 1.8;
    });
  } else {
    springs.eyes.to = 1;
  }

  if (next === "listening") {
    putHeadsetOn(body, wasBars ? 0.36 : 0);
    return;
  }
  takeHeadsetOff(body);
  if (next === "working") openLaptop(body, wasBars ? 0.45 : 0.1);
}

function becomeBars(body: Body) {
  const { springs, bars } = body;
  const worn = springs.headset.x < 0.6;
  springs.microphone.to = 0;
  springs.eyes.to = 0;
  springs.pitch.to = 0;
  springs.squash.v -= worn ? 2.6 : 3.4;
  body.after(0.06, () => {
    springs.headset.tune(1.45, 0.9);
    springs.headset.to = body.above;
    springs.headsetOpen.to = 1;
    if (worn) springs.headset.v += 7;
  });
  body.after(worn ? 0.17 : 0.11, () => {
    springs.morph.to = 1;
    for (const bar of bars) bar.height.v += 3;
  });
}

function putHeadsetOn(body: Body, wait: number) {
  const { springs } = body;
  body.after(wait, () => {
    body.look(0.05, 0.3, 0.5);
    springs.wide.to = 1.14;
  });
  body.after(wait + 0.14, () => {
    springs.headset.tune(1.75, 0.8);
    springs.headset.to = 0;
    springs.headsetTilt.v += 1.6;
  });
  body.after(wait + 0.42, () => {
    springs.headsetOpen.to = 0;
    springs.wide.to = 1;
  });
  body.after(wait + 0.62, () => {
    springs.microphone.to = 1;
    springs.smile.to = 1;
  });
  body.after(wait + 1.35, () => {
    springs.smile.to = 0;
  });
}

function takeHeadsetOff(body: Body) {
  const { springs } = body;
  springs.microphone.to = 0;
  body.after(0.08, () => {
    springs.headsetOpen.to = 1;
  });
  body.after(0.14, () => {
    if (springs.headset.x < 0.6) {
      springs.squash.v += 2;
      body.look(0, 0.3, 0.55);
    }
    springs.headset.tune(1.35, 0.95);
    springs.headset.to = body.above;
  });
}

function openLaptop(body: Body, wait: number) {
  const { springs } = body;
  body.nextMove = body.clock + wait + 1.5;
  body.after(wait, () => {
    body.look(0.12, -0.5, 0.75);
    springs.squash.v += 2.2;
  });
  body.after(wait + 0.16, () => {
    springs.laptop.tune(1.7, 0.72);
    springs.laptop.to = 0;
  });
  body.after(wait + 0.5, () => {
    springs.lid.to = 1;
    springs.wide.to = 1.12;
    springs.squash.v += 1.6;
  });
  body.after(wait + 0.95, () => {
    springs.wide.to = 1;
  });
}

function closeLaptop(body: Body) {
  const { springs } = body;
  springs.lid.to = 0;
  springs.leftHand.to = 0;
  springs.rightHand.to = 0;
  body.after(0.14, () => {
    springs.laptop.tune(1.5, 0.95);
    springs.laptop.to = body.below;
  });
}
