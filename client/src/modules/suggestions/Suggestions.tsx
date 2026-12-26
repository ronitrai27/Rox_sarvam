/** Four or five things ROX could do next, as small badges below the face. On a phone they are one row to swipe. */
import { Sparkles } from "lucide-react";
import { useSuggestions } from "./useSuggestions";

export function Suggestions() {
  const { suggestions, starting, problem, start } = useSuggestions();
  if (suggestions.length === 0 && !problem) return null;

  return (
    <div className="pointer-events-auto flex w-full flex-col items-center gap-2">
      <ul
        aria-label="Suggestions"
        className="caption-line -mx-5 flex w-screen max-w-3xl gap-2 overflow-x-auto px-5 py-1 [scrollbar-width:none] md:mx-0 md:w-full md:flex-wrap md:justify-center md:px-0"
      >
        {suggestions.map((suggestion) => (
          <li
            key={suggestion.id}
            className="shrink-0 max-md:first:ml-auto max-md:last:mr-auto"
          >
            <button
              type="button"
              title={suggestion.why}
              aria-label={`${suggestion.title}. ${suggestion.why}`}
              disabled={starting !== undefined}
              onClick={() => start(suggestion)}
              className="flex h-11 cursor-pointer items-center gap-2 rounded-full bg-white/80 pr-4 pl-3.5 text-sm font-medium ring-1 ring-black/10 transition-colors hover:bg-white hover:ring-coral/60 disabled:cursor-default disabled:opacity-50"
            >
              <Sparkles
                className="size-4 text-coral"
                strokeWidth={1.75}
                aria-hidden
              />
              {suggestion.title}
            </button>
          </li>
        ))}
      </ul>
      {problem && (
        <p role="alert" className="text-sm text-red-700">
          {problem}
        </p>
      )}
    </div>
  );
}
