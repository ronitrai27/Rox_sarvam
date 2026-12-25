/** A small note while ROX uses its own computer. View opens the live screen. */
import { useState } from "react";
import { ComputerDialog } from "./ComputerDialog";
import { isActive } from "./learn";
import { StepIcon } from "./StepIcon";
import type { Activity } from "./useActivity";

export function Computer({ jobs, open, send }: Activity) {
  const [watching, setWatching] = useState("");
  const job = jobs.findLast(
    (one) => isActive(one) && one.steps.some((step) => step.app === "computer"),
  );
  const watched = jobs.find((one) => one.id === watching);

  return (
    <>
      {job && (
        <div
          className={`pointer-events-none fixed inset-x-0 z-10 flex justify-center ${open ? "top-34 lg:top-20 lg:right-[26.75rem]" : "top-34 lg:top-20"}`}
        >
          <div className="activity-toast pointer-events-auto flex flex-col items-center gap-2 rounded-2xl bg-white p-3 shadow-lg shadow-black/5 ring-1 ring-black/5">
            <output className="flex items-center gap-2 pr-1 text-sm font-medium">
              <StepIcon
                step={{
                  key: "",
                  kind: "tool",
                  state: "done",
                  title: "",
                  began: 0,
                  app: "computer",
                }}
              />
              ROX is using its computer
            </output>
            <button
              type="button"
              onClick={() => setWatching(job.id)}
              className="h-11 w-full cursor-pointer rounded-full bg-foreground text-sm font-medium text-white transition-colors hover:bg-black/80"
            >
              View
            </button>
          </div>
        </div>
      )}
      {watched && (
        <ComputerDialog
          job={watched}
          send={send}
          onClose={() => setWatching("")}
        />
      )}
    </>
  );
}
