/** What a section shows until the settings are there: the logo, or why they could not be loaded. */
import { LoadingCreature } from "@/modules/brand/Loader";
import type { Saved } from "./useSettings";

export function Waiting({
  problem,
  load,
}: Pick<Saved, "problem"> & { load: () => void }) {
  if (!problem) {
    return (
      <div className="grid h-48 place-items-center">
        <LoadingCreature />
      </div>
    );
  }
  return (
    <p role="alert" className="mt-5 text-sm text-red-700">
      {problem}{" "}
      <button
        type="button"
        onClick={load}
        className="cursor-pointer font-medium underline"
      >
        Try again
      </button>
    </p>
  );
}
