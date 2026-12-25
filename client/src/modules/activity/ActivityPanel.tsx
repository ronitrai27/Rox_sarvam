/** The side panel with everything the background agents do, live. A phone shows it above the call, a laptop on the right. */
import { PanelRightClose, PanelRightOpen } from "lucide-react";
import { LoadingCreature } from "@/modules/brand/Loader";
import { JobStory } from "./JobStory";
import { isActive } from "./learn";
import type { Activity } from "./useActivity";

export function ActivityPanel(activity: Activity) {
  const { jobs, ready, online, workerAwake, open, setOpen, problem, send } =
    activity;
  const working = jobs.filter(isActive).length;
  const waiting = jobs.some((job) => job.state === "waiting");

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="fixed top-20 right-5 z-10 flex h-11 cursor-pointer items-center gap-2 rounded-full bg-white px-4 text-sm font-medium shadow-lg shadow-black/5 ring-1 ring-black/5 transition-colors hover:bg-black/[0.03] md:right-8"
      >
        <PanelRightOpen className="size-4" aria-hidden />
        {waiting
          ? "ROX needs your yes"
          : working
            ? `${working} working`
            : "Activity"}
        {waiting && (
          <span className="size-2 rounded-full bg-coral" aria-hidden />
        )}
      </button>
    );
  }

  return (
    <aside
      aria-label="Activity"
      className="activity-panel fixed inset-x-2 top-18 bottom-[44%] z-20 flex flex-col rounded-3xl bg-white shadow-2xl shadow-black/10 ring-1 ring-black/5 lg:top-20 lg:right-3 lg:bottom-3 lg:left-auto lg:w-104"
    >
      <header className="flex h-15 shrink-0 items-center justify-between pr-3 pl-5">
        <h2 className="text-lg font-semibold tracking-tight">Activity</h2>
        <button
          type="button"
          aria-label="Close activity"
          onClick={() => setOpen(false)}
          className="grid size-11 cursor-pointer place-items-center rounded-full transition-colors hover:bg-black/5"
        >
          <PanelRightClose className="size-5" strokeWidth={1.75} aria-hidden />
        </button>
      </header>

      {(problem || !online) && (
        <p role="alert" className="px-5 pb-3 text-sm text-red-700">
          {problem ||
            "Connection lost. Your jobs keep running, reconnecting now."}
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5 [scrollbar-color:rgb(0_0_0/0.15)_transparent] [scrollbar-width:thin]">
        {!ready && online && (
          <div className="grid h-full place-items-center">
            <LoadingCreature />
          </div>
        )}
        {ready && !jobs.length && (
          <p className="text-pretty text-quiet">
            Nothing here yet. Ask ROX to do something, and every step shows up
            here.
          </p>
        )}
        <ul className="divide-y divide-black/5">
          {jobs.toReversed().map((job, place) => (
            <li key={job.id} className="py-3 first:pt-0">
              <JobStory
                job={job}
                newest={place === 0}
                workerAwake={workerAwake}
                send={send}
              />
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}
