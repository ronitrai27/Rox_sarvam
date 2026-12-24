/** The living O of ROX: a round body with two arms hidden inside it, and eyes. Drawn around the point 0,0. */
import { useId } from "react";

export function Creature() {
  const id = useId();

  return (
    <>
      <linearGradient
        id={`${id}sunset`}
        gradientUnits="userSpaceOnUse"
        x1="-14"
        y1="-46"
        x2="14"
        y2="48"
      >
        <stop offset="0" stopColor="#f9633f" />
        <stop offset="0.5" stopColor="#ff9a55" />
        <stop offset="0.78" stopColor="#f58fb0" />
        <stop offset="1" stopColor="#7f9fe6" />
      </linearGradient>
      <g className="creature" fill={`url(#${id}sunset)`}>
        <circle className="creature-body" r="46" />
        <Arm angle={45} />
        <Arm angle={-45} />
      </g>
    </>
  );
}

export function Eyes() {
  return (
    <g className="creature-eyes" fill="#fff">
      <ellipse className="creature-eye" cx="-13" rx="7" ry="11" />
      <ellipse className="creature-eye" cx="13" rx="7" ry="11" />
    </g>
  );
}

function Arm({ angle }: { angle: number }) {
  return (
    <g transform={`rotate(${angle})`}>
      <rect
        className="creature-arm"
        x="-54"
        y="-16"
        width="108"
        height="32"
        rx="16"
      />
    </g>
  );
}
