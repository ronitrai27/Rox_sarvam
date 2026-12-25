/** A black tile with nine pixels. Each kind of work has its own colour and its own wave; a finished job gets a sign instead. */
import { Check, X } from "lucide-react";
import type { Job } from "./types";

const PLACES = [0, 1, 2, 3, 4, 5, 6, 7, 8];

const LOOKS: Record<string, { color: string; wave: string }> = {
  thinking: { color: "#ff7a5c", wave: "012123234" },
  waiting: { color: "#ffd24a", wave: "0.0.6.0.0" },
  web: { color: "#ff9a3d", wave: "0127.3654" },
  gmail: { color: "#ff86b4", wave: "000222444" },
  github: { color: "#4fd1a1", wave: "..4.23012" },
  slack: { color: "#ffd24a", wave: "052716384" },
  googlecalendar: { color: "#5cc8ff", wave: "012345678" },
  computer: { color: "#b58cff", wave: "036147258" },
  other: { color: "#8f9bff", wave: "024024024" },
};

type Props = { state: Job["state"]; work: string };

export function Pixels({ state, work }: Props) {
  const { color, wave } = LOOKS[work] ?? LOOKS.other;
  const Sign = { done: Check, failed: X, stopped: X, other: null }[
    state === "done" || state === "failed" || state === "stopped"
      ? state
      : "other"
  ];

  return (
    <span
      className="grid size-10 shrink-0 place-items-center rounded-xl bg-black text-white"
      aria-hidden
    >
      {Sign ? (
        <Sign className="size-5" />
      ) : (
        <span className="grid grid-cols-3 gap-[1.5px]" style={{ color }}>
          {PLACES.map((place) => (
            <i
              key={place}
              className={`size-[7px] rounded-[1.5px] bg-current opacity-20 ${wave[place] === "." ? "" : "pixel"}`}
              style={{
                animationDelay: `${Number(wave[place]) * 0.11 - 1.35}s`,
              }}
            />
          ))}
        </span>
      )}
    </span>
  );
}
