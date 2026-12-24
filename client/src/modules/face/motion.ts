/** The maths of movement. A spring chases its target `to`, so any motion can be interrupted halfway and still flow. */
export const clamp = (x: number, low = 0, high = 1) =>
  Math.min(high, Math.max(low, x));

export const mix = (a: number, b: number, t: number) => a + (b - a) * t;

export const smooth = (from: number, to: number, x: number) => {
  const t = clamp((x - from) / (to - from));
  return t * t * (3 - 2 * t);
};

export const random = (from: number, to: number) =>
  from + Math.random() * (to - from);

export class Spring {
  to: number;
  v = 0;
  private stiffness = 0;
  private friction = 0;

  constructor(
    public x: number,
    speed: number,
    damping: number,
  ) {
    this.to = x;
    this.tune(speed, damping);
  }

  tune(speed: number, damping: number) {
    const w = 2 * Math.PI * speed;
    this.stiffness = w * w;
    this.friction = 2 * damping * w;
  }

  step(dt: number) {
    this.v +=
      ((this.to - this.x) * this.stiffness - this.v * this.friction) * dt;
    this.x += this.v * dt;
  }
}
