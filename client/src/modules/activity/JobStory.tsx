/** One job from start to end: what was asked, every step on a line, the result, and what it took. */
import { ChevronDown, Square, ThumbsDown, ThumbsUp } from "lucide-react";
import { Linked } from "./Linked";
import { isActive } from "./learn";
import { Question } from "./Question";
import { StepRow } from "./StepRow";
import type { Job } from "./types";
import type { Activity } from "./useActivity";
import { duration, useNow } from "./useNow";

type Props = {
  job: Job;
  newest: boolean;
  workerAwake: boolean;
  send: Activity["send"];
};

const STATES = {
  queued: "Waiting to start",
  running: "Working",
  waiting: "Needs your yes",
  done: "Done",
  failed: "Failed",
  stopped: "Stopped",
};

export function JobStory({ job, newest, workerAwake, send }: Props) {
  const active = isActive(job);
  const now = useNow(active);
  const paused = active && job.state !== "waiting" && !workerAwake;

  return (
    <details open={newest || active} className="group/job">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-3">
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{job.title}</span>
          <span
            className={`block text-sm ${job.state === "failed" ? "text-red-700" : "text-quiet"}`}
          >
            {paused ? "Paused" : STATES[job.state]}
          </span>
        </span>
        {active && (
          <button
            type="button"
            onClick={(event) => {
              event.preventDefault();
              send(job, "stop", {});
            }}
            className="flex h-10 cursor-pointer items-center gap-2 rounded-full bg-black/5 px-4 text-sm font-medium hover:bg-black/10"
          >
            <Square className="size-3 fill-current" aria-hidden />
            Stop
          </button>
        )}
        <ChevronDown
          className="size-4 shrink-0 text-quiet transition-transform group-open/job:rotate-180 motion-reduce:transition-none"
          aria-hidden
        />
      </summary>

      <p className="mt-2 mb-4 ml-auto w-fit max-w-[88%] rounded-3xl bg-foreground px-4 py-2.5 text-[0.9375rem] text-white wrap-anywhere">
        {job.task}
      </p>

      <ol>
        {job.steps.map((step) =>
          step.state === "asking" ? (
            <li key={step.key} className="step relative">
              <Question
                step={step}
                onAnswer={(yes) =>
                  send(job, "answers", { call: step.key, yes })
                }
              />
            </li>
          ) : (
            <StepRow key={step.key} step={step} now={now} />
          ),
        )}
      </ol>

      {paused && (
        <p className="mt-1 ml-11 rounded-2xl bg-coral/10 p-3.5 text-sm">
          Waiting for a worker. The job goes on by itself from the last finished
          step.
        </p>
      )}
      {job.result && (
        <p
          className={`mt-2 ml-11 whitespace-pre-line wrap-anywhere ${job.state === "failed" ? "text-red-700" : ""}`}
        >
          <Linked>{job.result.replaceAll("**", "")}</Linked>
        </p>
      )}

      <div className="mt-2 ml-11 flex min-h-11 items-center gap-4 text-sm text-quiet tabular-nums">
        <span>{duration((job.ended ?? now) - job.began)}</span>
        <span
          title={`This job may use up to ${job.tokenLimit.toLocaleString("en-IN")} tokens`}
        >
          {job.tokens.toLocaleString("en-IN")} tokens
        </span>
        {!active && (
          <span className="-mr-2 ml-auto flex">
            <Opinion job={job} send={send} good />
            <Opinion job={job} send={send} good={false} />
          </span>
        )}
      </div>
    </details>
  );
}

function Opinion({
  job,
  send,
  good,
}: Pick<Props, "job" | "send"> & { good: boolean }) {
  const chosen = job.liked === good;
  const Icon = good ? ThumbsUp : ThumbsDown;

  return (
    <button
      type="button"
      aria-label={good ? "Good work" : "Not good"}
      aria-pressed={chosen}
      onClick={() => send(job, "rating", { liked: chosen ? null : good })}
      className="grid size-11 cursor-pointer place-items-center rounded-full transition-colors hover:bg-black/5 aria-pressed:text-foreground"
    >
      <Icon
        className={`size-4.5 ${chosen ? "fill-coral/40" : ""}`}
        strokeWidth={1.75}
        aria-hidden
      />
    </button>
  );
}
