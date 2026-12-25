/** The loading states: the creature alone, changing shape. `Loader` fills the screen, `LoadingCreature` sits where you put it. */
import { Creature, Eyes } from "./Creature";
import { Melt } from "./Melt";

export function LoadingCreature() {
  return (
    <svg
      viewBox="-64 -64 128 128"
      className="loader size-24"
      role="img"
      aria-label="Loading"
    >
      <Melt>
        <Creature />
      </Melt>
      <Eyes />
    </svg>
  );
}

export function Loader({ className }: { className?: string }) {
  return (
    <output
      className={`fixed inset-0 z-50 grid place-items-center bg-background ${className ?? ""}`}
    >
      <LoadingCreature />
    </output>
  );
}
