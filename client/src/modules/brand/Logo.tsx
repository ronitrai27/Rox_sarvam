/** The ROX logo: a clean, bold R and X, with the living creature as the O. */
import { Creature, Eyes } from "./Creature";
import { Melt } from "./Melt";

const R =
  "M0 100V0H39.3Q50.2 0 58.6 4.2Q67.1 8.5 71.8 15.9Q76.6 23.4 76.6 33.1Q76.6 43 71.5 50.6Q66.5 58.2 58 62.3L80.6 100H54.3L35.1 66.4H23V100ZM23 45.3H38.6Q42.6 45.3 45.7 43.8Q48.8 42.2 50.7 39.4Q52.5 36.6 52.5 33.1Q52.5 27.8 48.5 24.4Q44.5 21 38.1 21H23Z";
const X =
  "M196.6 100 233 48.6 197.5 0H224.9L245.9 30.1L266.7 0H294.1L258.7 48.5L295 100H267.3L245.9 67.6L224.3 100Z";

export function Logo({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 -4 295 108"
      className={`logo ${className ?? ""}`}
      role="img"
      aria-label="ROX"
    >
      <path d={R} fill="currentColor" />
      <g transform="translate(138 50) scale(1.1)">
        <Melt sharpness={6}>
          <Creature />
        </Melt>
        <Eyes />
      </g>
      <path d={X} fill="currentColor" />
    </svg>
  );
}
