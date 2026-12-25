/** Shown while a call connects: your microphone on one side, ROX on the other, and coral dots running between them. */
import { Creature, Eyes } from "@/modules/brand/Creature";

const DOTS = [0, 1, 2, 3];

export function Connecting() {
  return (
    <svg
      viewBox="0 0 176 40"
      className="h-11 w-48 fill-none stroke-2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="20" cy="20" r="18" className="fill-black/5" />
      <path
        className="stroke-foreground"
        d="M20 11a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3zM13.5 19.5a6.5 6.5 0 0 0 13 0M20 26v3"
      />
      {DOTS.map((dot) => (
        <circle
          key={dot}
          cx={55 + dot * 22}
          cy="20"
          r="3.5"
          className="connecting-dot fill-coral"
          style={{ animationDelay: `${dot * 160}ms` }}
        />
      ))}
      <g className="stroke-none" transform="translate(156 20)">
        <g transform="scale(0.39)">
          <Creature />
          <Eyes />
        </g>
      </g>
    </svg>
  );
}
