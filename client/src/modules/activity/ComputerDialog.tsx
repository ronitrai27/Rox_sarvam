/** The live screen of ROX's computer with its mouse, and the step it is on. The user only looks; a question can be answered here too. */
import { Dialog } from "@/modules/brand/Dialog";
import { LoadingCreature } from "@/modules/brand/Loader";
import { isActive } from "./learn";
import { Question } from "./Question";
import type { Job } from "./types";
import type { Activity } from "./useActivity";
import { useLiveScreen } from "./useLiveScreen";

type Props = { job: Job; send: Activity["send"]; onClose: () => void };

export function ComputerDialog({ job, send, onClose }: Props) {
  const active = isActive(job);
  const { frame, url, live } = useLiveScreen(job.id, active);
  const step = job.steps.findLast((one) => one.state === "now");
  const question = job.steps.find((one) => one.state === "asking");
  const doing = question ? "Needs your yes" : (step?.title ?? "Thinking");
  const about = step?.args?.url ?? step?.args?.name;

  return (
    <Dialog
      titleId="computer-title"
      onClose={onClose}
      className="flex max-h-[94dvh] w-[min(94vw,calc((100dvh-9rem)*1.6))] max-w-none flex-col"
    >
      <header className="flex h-16 shrink-0 flex-col justify-center pr-16 pl-5 leading-tight">
        <h2 id="computer-title" className="truncate font-semibold">
          {active ? "ROX is using its computer" : "ROX is finished here"}
        </h2>
        <output className="truncate text-sm text-quiet">
          {active ? doing : job.title}
          {typeof about === "string" && `: ${about}`}
        </output>
      </header>

      <div className="relative aspect-[1280/800] min-h-0 shrink bg-black/[0.03]">
        {active && url && (
          <iframe
            ref={frame}
            src={url}
            title="The live screen of ROX's computer"
            sandbox="allow-scripts allow-same-origin"
            referrerPolicy="no-referrer"
            tabIndex={-1}
            className={`pointer-events-none size-full transition-opacity duration-300 ${live ? "" : "opacity-0"}`}
          />
        )}
        {active && !live && (
          <div className="absolute inset-0 grid place-items-center">
            <LoadingCreature />
          </div>
        )}
        {!active && (
          <p className="absolute inset-0 grid place-items-center p-6 text-center text-pretty text-quiet">
            The computer is switched off. The report is in Activity.
          </p>
        )}
      </div>

      {question && (
        <div className="max-h-[55dvh] shrink-0 overflow-y-auto p-4">
          <Question
            key={question.key}
            step={question}
            onAnswer={(yes) =>
              send(job, "answers", { call: question.key, yes })
            }
          />
        </div>
      )}
    </Dialog>
  );
}
