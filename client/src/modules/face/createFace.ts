/** Brings the face to life on a canvas. Use `setMode` and `setLoudness` (0 to 1) to drive it, `remove` when done.
 * Read the folder in this order: body, modes, gestures, habits, pose, painter, shader. */
import { Body, type Mode } from "./body";
import { nextGesture, playGesture, stepGesture } from "./gestures";
import { stepBlink, stepHabits } from "./habits";
import { changeMode } from "./modes";
import { Painter, type View } from "./painter";
import { type Pointer, Pose } from "./pose";

export type Face = {
  setMode: (mode: Mode) => void;
  setLoudness: (level: number) => void;
  remove: () => void;
};

const STEP = 1 / 240;
const SLOWEST_FRAME = 0.05;

export function createFace(canvas: HTMLCanvasElement): Face | null {
  const gl = canvas.getContext("webgl", { antialias: false, alpha: false });
  if (!gl) return null;

  const body = new Body(matchMedia("(prefers-reduced-motion: reduce)"));
  const pointer: Pointer = { x: 0, y: 0, seen: -9 };
  const pose = new Pose(body, pointer);
  const view: View = { x: 0, y: 0, height: 1, size: 100 };
  const listeners = new AbortController();
  const { signal } = listeners;

  let painter = new Painter(gl);
  let pixels = 1;
  let loudness = 0;
  let frame = 0;
  let last = performance.now();
  let owed = 0;

  function resize() {
    const { clientWidth: width, clientHeight: height } = canvas;
    pixels = Math.min(devicePixelRatio || 1, 2.5);
    canvas.width = Math.round(width * pixels);
    canvas.height = Math.round(height * pixels);
    view.size = Math.min(width / 4.3, height / 6.4, 132);
    view.x = width / 2;
    view.y = height * (width < 1024 ? 0.38 : 0.34);
    view.height = height;
    moveOffscreenParts(
      view.y / view.size + 1,
      -(height - view.y) / view.size - 0.5,
    );
  }

  function moveOffscreenParts(above: number, below: number) {
    const { headset, laptop } = body.springs;
    if (headset.to === body.above) headset.to = headset.x = above;
    if (laptop.to === body.below) laptop.to = laptop.x = below;
    body.above = above;
    body.below = below;
  }

  function step() {
    body.clock += STEP;
    body.runPlans();
    if (!body.calm) stepHabits(body);
    stepGesture(body);
    pose.step(STEP, loudness);
    stepBlink(body, STEP);
  }

  function draw(now: number) {
    frame = requestAnimationFrame(draw);
    owed += Math.min(SLOWEST_FRAME, (now - last) / 1000);
    last = now;
    for (; owed >= STEP; owed -= STEP) step();
    painter.draw(body, view, pixels);
  }

  function fromCentre(event: MouseEvent) {
    const box = canvas.getBoundingClientRect();
    return {
      x: (event.clientX - box.left - view.x) / view.size,
      y: (view.y - event.clientY + box.top) / view.size,
    };
  }

  function follow(event: PointerEvent) {
    const { x, y } = fromCentre(event);
    const pull = 1.35 / (Math.hypot(x, y) + 1.6);
    pointer.x = x * pull;
    pointer.y = y * pull;
    pointer.seen = body.clock;
  }

  function poke(event: MouseEvent) {
    const { x, y } = fromCentre(event);
    if (Math.hypot(x, y) < 1.25) playGesture(body, nextGesture());
  }

  const watcher = new ResizeObserver(resize);
  watcher.observe(canvas);
  addEventListener("pointermove", follow, { signal });
  canvas.addEventListener("click", poke, { signal });
  canvas.addEventListener("webglcontextlost", (e) => e.preventDefault(), {
    signal,
  });
  canvas.addEventListener(
    "webglcontextrestored",
    () => {
      painter = new Painter(gl);
    },
    { signal },
  );
  resize();
  frame = requestAnimationFrame(draw);

  return {
    setMode: (mode) => changeMode(body, mode),
    setLoudness: (level) => {
      loudness = level;
    },
    remove() {
      cancelAnimationFrame(frame);
      watcher.disconnect();
      listeners.abort();
    },
  };
}
