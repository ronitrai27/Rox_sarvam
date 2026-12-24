/** The ghost that stands in for a guest's photo. */
import { useId } from "react";

const BODY =
  "M36 22C43 14 52 11 61 11C81 11 95 27 95 46C95 65 81 81 62 83C54 84 47 85 41 83C35 81 38 74 32 73C27 72 24 76 20 71C16 66 23 62 19 57C16 53 9 54 9 47C9 39 19 41 25 36C30 32 31 27 36 22Z";

export function Ghost({ className }: { className?: string }) {
  const id = useId();

  return (
    <svg viewBox="-12 -10 124 124" className={className} aria-hidden="true">
      <defs>
        <Glow id={`${id}pink`} color="#ffc4c9" cx={38} cy={48} />
        <Glow id={`${id}lilac`} color="#dcd9ff" cx={60} cy={18} />
        <Glow id={`${id}green`} color="#a5efc0" cx={62} cy={68} />
        <Glow id={`${id}blue`} color="#a8ebfb" cx={86} cy={58} />
      </defs>
      <rect x="-12" y="-10" width="124" height="124" fill="#0b0b0d" />
      <g fill="#8d8d92">
        <path d={BODY} transform="translate(-4 4)" />
        <circle cx="5" cy="61" r="2.6" />
        <circle cx="25" cy="84" r="3.6" />
      </g>
      <path d={BODY} fill="#fff" />
      {["pink", "lilac", "green", "blue"].map((color) => (
        <path key={color} d={BODY} fill={`url(#${id}${color})`} />
      ))}
      <g fill="#111">
        <ellipse className="creature-eye" cx="63" cy="46" rx="5.4" ry="8" />
        <ellipse className="creature-eye" cx="82" cy="46" rx="5.4" ry="8" />
      </g>
    </svg>
  );
}

function Glow(props: { id: string; color: string; cx: number; cy: number }) {
  return (
    <radialGradient
      id={props.id}
      gradientUnits="userSpaceOnUse"
      cx={props.cx}
      cy={props.cy}
      r="26"
    >
      <stop offset="0" stopColor={props.color} />
      <stop offset="1" stopColor={props.color} stopOpacity="0" />
    </radialGradient>
  );
}
