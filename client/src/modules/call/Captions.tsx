/** The words of the call: what you said, what ROX answers, and one line about what is happening. */
import type { CallView } from "./types";

export function Captions({ before, said, hint, problem }: CallView) {
  return (
    <div className="flex min-h-0 w-full max-w-2xl flex-1 flex-col items-center gap-3 text-center">
      {before && (
        <p dir="auto" className="line-clamp-2 text-quiet">
          {before}
        </p>
      )}
      {said.text && (
        <p
          dir="auto"
          aria-live="polite"
          className={`pointer-events-auto max-h-full overflow-y-auto text-xl font-semibold text-balance md:text-2xl ${said.final ? "" : "text-quiet"}`}
        >
          {said.text}
        </p>
      )}
      {problem ? (
        <p role="alert" className="text-balance text-red-700">
          {problem}
        </p>
      ) : (
        <output className="text-balance text-quiet">{hint}</output>
      )}
    </div>
  );
}
