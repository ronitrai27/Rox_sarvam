/** Draws the face on the graphics card: body, eyes, headset, voice bars and laptop. The first colour in `main` is the page background. */
export const FACE = `precision highp float;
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
  vec3 col = vec3(.988, .984, .98);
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

export const WHOLE_CANVAS =
  "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }";
