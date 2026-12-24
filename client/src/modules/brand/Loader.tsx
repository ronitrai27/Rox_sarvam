/** The full-screen loading state: the creature alone, changing shape in the centre. */
import { Creature, Eyes } from "./Creature";
import { Melt } from "./Melt";

export function Loader({ className }: { className?: string }) {
  return (
    <output
      aria-label="Loading"
      className={`fixed inset-0 z-50 grid place-items-center bg-background ${className ?? ""}`}
    >
      <svg
        viewBox="-64 -64 128 128"
        className="loader size-24"
        aria-hidden="true"
      >
        <Melt>
          <Creature />
        </Melt>
        <Eyes />
      </svg>
    </output>
  );
}
