/** The side panel with everything the background agents do, live. While it is closed, a toast says what is going on. On a phone it slides in from the side, and only when it is opened. */
import { PanelRightClose, PanelRightOpen } from "lucide-react";
import { LoadingCreature } from "@/modules/brand/Loader";
import { JobStory } from "./JobStory";
import { Toast } from "./Toast";
import type { Activity } from "./useActivity";

export function ActivityPanel(activity: Activity) {
  const { jobs, ready, online, workerAwake, open, setOpen, problem, send } =
    activity;

  if (!open) {
    return (
      <>
        <button
          type="button"
          aria-label="Open activity"
          onClick={() => setOpen(true)}
          className="fixed top-20 right-5 z-10 flex h-11 min-w-11 cursor-pointer items-center justify-center gap-2 rounded-full bg-white text-sm font-medium shadow-lg shadow-black/5 ring-1 ring-black/5 transition-colors hover:bg-black/[0.03] md:right-8 lg:px-4"
        >
          <PanelRightOpen className="size-5 lg:size-4" aria-hidden />
          <span className="hidden lg:inline">Activity</span>
        </button>
        <Toast
          jobs={jobs}
          workerAwake={workerAwake}
          onOpen={() => setOpen(true)}
        />
      </>
    );
  }

  return (
    <>
      <button
        type="button"
        aria-label="Close activity"
        tabIndex={-1}
        onClick={() => setOpen(false)}
        className="fixed inset-0 z-20 bg-black/20 lg:hidden"
      />
      <aside
        aria-label="Activity"
        className="activity-panel fixed inset-y-0 right-0 z-30 flex w-[min(24rem,88vw)] flex-col rounded-l-3xl bg-white shadow-2xl shadow-black/10 ring-1 ring-black/5 lg:top-20 lg:right-3 lg:bottom-3 lg:z-20 lg:w-104 lg:rounded-3xl"
      >
        <header className="flex h-15 shrink-0 items-center justify-between pr-3 pl-5">
          <h2 className="text-lg font-semibold tracking-tight">Activity</h2>
          <button
            type="button"
            aria-label="Close activity"
            onClick={() => setOpen(false)}
            className="grid size-11 cursor-pointer place-items-center rounded-full transition-colors hover:bg-black/5"
          >
            <PanelRightClose
              className="size-5"
              strokeWidth={1.75}
              aria-hidden
            />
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
    </>
  );
}
