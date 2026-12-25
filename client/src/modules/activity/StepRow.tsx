/** One step of a job. Open it to see what was sent to the app and what came back, or why it failed. */
import { ChevronRight } from "lucide-react";
import { StepIcon } from "./StepIcon";
import type { Step } from "./types";
import { duration } from "./useNow";

const ENDINGS = { failed: "Failed", refused: "Not done", asking: "Your yes" };

export function StepRow({ step, now }: { step: Step; now: number }) {
  const { state, args, lines, text } = step;
  const took = state === "now" ? now - step.began : step.ms;
  const hasMore = Boolean(args || lines?.length || text);
  const failed = state === "failed";

  return (
    <li className="step relative">
      <details
        open={(failed && step.kind !== "note") || step.kind === "plan"}
        className="group"
      >
        <summary
          className={`flex min-h-11 list-none items-center gap-3 rounded-xl ${hasMore ? "cursor-pointer" : ""}`}
        >
          <StepIcon step={step} />
          <span className="min-w-0 flex-1 truncate text-[0.9375rem]">
            <span className="font-medium">{step.title}</span>
            {step.app === "web" || !step.app ? null : (
              <span className="sr-only"> in {step.app}</span>
            )}
          </span>
          {state in ENDINGS && (
            <span
              className={`text-sm ${failed ? "text-red-700" : "text-quiet"}`}
            >
              {step.kind === "note" || step.kind === "check"
                ? ""
                : ENDINGS[state as keyof typeof ENDINGS]}
            </span>
          )}
          {took !== undefined && (
            <span className="text-sm text-quiet tabular-nums">
              {duration(took)}
            </span>
          )}
          <ChevronRight
            className={`size-4 shrink-0 text-quiet transition-transform group-open:rotate-90 motion-reduce:transition-none ${hasMore ? "" : "invisible"}`}
            aria-hidden
          />
        </summary>
        {hasMore && (
          <div className="mb-2 ml-11 space-y-3 rounded-2xl bg-black/[0.03] p-3.5 text-sm wrap-anywhere">
            {lines && step.kind === "plan" ? (
              <ol className="list-decimal space-y-1 pl-4">
                {lines.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ol>
            ) : (
              lines?.map((line) => (
                <p key={line} className="not-first:-mt-2 text-quiet">
                  {line}
                </p>
              ))
            )}
            {args && <Block name="Asked for">{pretty(args)}</Block>}
            {text &&
              (step.kind === "tool" && state !== "refused" ? (
                <Block name={failed ? "Why it failed" : "Came back"}>
                  {pretty(text)}
                </Block>
              ) : (
                <p className="whitespace-pre-line">{text}</p>
              ))}
          </div>
        )}
      </details>
    </li>
  );
}

function Block({ name, children }: { name: string; children: string }) {
  return (
    <div>
      <p className="mb-1 text-quiet">{name}</p>
      <pre className="max-h-56 overflow-auto font-sans whitespace-pre-wrap [scrollbar-width:thin]">
        {children}
      </pre>
    </div>
  );
}

function pretty(value: unknown): string {
  if (typeof value !== "string") return plain(value);
  try {
    return plain(JSON.parse(value));
  } catch {
    if (!value.startsWith("{")) return value;
    return value
      .replace(/[[\]{}]+/g, "")
      .replace(/,?"([\w-]+)":/g, "\n$1: ")
      .trim();
  }
}

function plain(value: unknown): string {
  return JSON.stringify(value, null, 2)
    .replace(/^[ ]*[[\]{}]+,?$\n?/gm, "")
    .replace(/^ {2}/gm, "")
    .replace(/"([\w-]+)": /g, "$1: ")
    .replace(/,$/gm, "");
}
