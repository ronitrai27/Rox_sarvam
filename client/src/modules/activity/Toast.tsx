/** One line that says what ROX is doing right now, while the panel is closed. A tap opens the panel. */
import { isActive } from "./learn";
import { Pixels } from "./Pixels";
import type { Job } from "./types";
import { duration, useNow } from "./useNow";

const STAYS_AFTER_THE_END = 8000;
const ENDINGS = { done: "Done", failed: "Failed", stopped: "Stopped" };

type Props = { jobs: Job[]; workerAwake: boolean; onOpen: () => void };

export function Toast({ jobs, workerAwake, onOpen }: Props) {
  const now = useNow(jobs.length > 0);
  const job =
    jobs.find((one) => one.state === "waiting") ??
    jobs.findLast(isActive) ??
    jobs.findLast((one) => now - (one.ended ?? 0) < STAYS_AFTER_THE_END);
  if (!job) return null;

  const step = job.steps.findLast((one) => one.state === "now");
  const work = job.state === "waiting" ? "waiting" : (step?.app ?? "thinking");

  return (
    <button
      type="button"
      onClick={onOpen}
      className="activity-toast fixed top-20 right-19 left-19 z-10 lg:top-4 mx-auto flex max-w-sm cursor-pointer items-center gap-2.5 rounded-2xl bg-white p-1.5 pr-3.5 text-left shadow-lg shadow-black/5 ring-1 ring-black/5"
    >
      <Pixels state={job.state} work={work} />
      <span className="min-w-0 flex-1 text-sm leading-tight">
        <span className="block truncate font-semibold">{job.title}</span>
        <output
          key={doing(job, step?.title, workerAwake)}
          className={`caption-line block truncate ${job.state === "failed" ? "text-red-700" : "text-quiet"}`}
        >
          {doing(job, step?.title, workerAwake)}
        </output>
      </span>
      <span className="text-xs text-quiet tabular-nums" aria-hidden>
        {duration((job.ended ?? now) - job.began)}
      </span>
    </button>
  );
}

function doing(job: Job, step: string | undefined, workerAwake: boolean) {
  if (job.state === "waiting") return "Needs your yes";
  if (job.state === "queued" || job.state === "running") {
    if (!workerAwake) return "Paused";
    return step ?? (job.steps.length ? "Thinking" : "Starting");
  }
  return ENDINGS[job.state];
}
