/** The words of the call: what you said, what ROX answers, and one line about what is happening. */
import { Connecting } from "./Connecting";
import { SmoothText } from "./SmoothText";
import type { CallView } from "./types";

const ROX_WORD_DELAY = 70;

export function Captions({ status, before, said, hint, problem }: CallView) {
  const byRox = said.who === "rox";

  return (
    <div className="flex min-h-0 w-full max-w-2xl flex-1 flex-col items-center gap-3 text-center">
      {before && (
        <p
          key={before}
          dir="auto"
          className="caption-line line-clamp-2 text-quiet"
        >
          {before}
        </p>
      )}
      {said.text && (
        <p
          key={byRox ? said.text : "you"}
          dir="auto"
          aria-live="polite"
          className={`pointer-events-auto -mb-3 max-h-full overflow-y-auto pb-3 text-xl font-semibold transition-colors duration-300 md:text-2xl ${byRox ? "text-balance" : ""} ${said.final ? "" : "text-quiet"}`}
        >
          <SmoothText text={said.text} wordDelay={byRox ? ROX_WORD_DELAY : 0} />
        </p>
      )}
      {problem ? (
        <p role="alert" className="text-balance text-red-700">
          {problem}
        </p>
      ) : (
        <output key={hint} className="caption-line text-balance text-quiet">
          {status === "connecting" && <Connecting />}
          <span className={status === "connecting" ? "sr-only" : ""}>
            {hint}
          </span>
        </output>
      )}
    </div>
  );
}
