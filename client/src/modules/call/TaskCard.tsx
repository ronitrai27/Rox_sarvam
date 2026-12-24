/** One background task: what it is, what is happening now, and Yes or No when it needs you. */
import { useState } from "react";
import { Creature, Eyes } from "@/modules/brand/Creature";
import type { Approval, Task } from "./types";

type Props = { task: Task; onDecide: (yes: boolean) => void };

const ENDINGS = { done: "Done", failed: "Failed", cancelled: "Stopped" };

function statusOf({ state, steps }: Task) {
  if (state === "waiting") return "Needs your yes";
  if (state === "running") {
    return steps.findLast((step) => !step.done)?.doing ?? "Thinking";
  }
  return ENDINGS[state];
}

export function TaskCard({ task, onDecide }: Props) {
  const { approval, steps, result } = task;

  return (
    <details
      open={Boolean(approval)}
      className="rounded-3xl bg-white p-4 wrap-anywhere shadow-lg shadow-black/5 ring-1 ring-black/5"
    >
      <summary className="flex cursor-pointer list-none items-center gap-3">
        <Mark state={task.state} />
        <span className="min-w-0">
          <span className="block truncate font-semibold">{task.title}</span>
          <span className="block truncate text-sm text-quiet">
            {statusOf(task)}
          </span>
        </span>
      </summary>

      {approval ? (
        <Question approval={approval} onDecide={onDecide} />
      ) : (
        <div className="mt-3 text-sm">
          <ol className="text-quiet">
            {steps.map((step, i) => (
              <li key={`${i}${step.tool}`}>
                {step.refused ? "✕" : step.done ? "✓" : "…"} {step.doing}
              </li>
            ))}
          </ol>
          {result && <p className="mt-2">{result}</p>}
        </div>
      )}
    </details>
  );
}

function Question({
  approval,
  onDecide,
}: {
  approval: Approval;
  onDecide: (yes: boolean) => void;
}) {
  const [answered, setAnswered] = useState(false);
  const buttonStyle =
    "h-11 flex-1 cursor-pointer rounded-full font-medium transition-colors disabled:opacity-50";

  function answer(yes: boolean) {
    setAnswered(true);
    onDecide(yes);
  }

  return (
    <div className="mt-3 text-sm">
      <p className="font-semibold">{approval.action}?</p>
      <dl className="mt-2">
        {Object.entries(approval.details).map(([name, value]) => (
          <div key={name} className="mb-2">
            <dt className="text-quiet capitalize">{name}</dt>
            <dd className="whitespace-pre-line">
              {Array.isArray(value) ? value.join(", ") : value}
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-3 flex gap-2">
        <button
          type="button"
          disabled={answered}
          onClick={() => answer(true)}
          className={`${buttonStyle} bg-foreground text-white hover:bg-black/80`}
        >
          Yes
        </button>
        <button
          type="button"
          disabled={answered}
          onClick={() => answer(false)}
          className={`${buttonStyle} bg-black/5 hover:bg-black/10`}
        >
          No
        </button>
      </div>
    </div>
  );
}

function Mark({ state }: { state: Task["state"] }) {
  if (state === "running") {
    return (
      <svg
        viewBox="-56 -56 112 112"
        className="loader size-9 shrink-0"
        aria-hidden="true"
      >
        <Creature />
        <Eyes />
      </svg>
    );
  }
  const waiting = state === "waiting";
  return (
    <span
      aria-hidden="true"
      className={`grid size-9 shrink-0 place-items-center rounded-full font-semibold ${waiting ? "bg-coral text-white" : "bg-black/5"}`}
    >
      {waiting ? "?" : state === "done" ? "✓" : "✕"}
    </span>
  );
}
