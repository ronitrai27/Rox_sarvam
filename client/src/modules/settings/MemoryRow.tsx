/** One thing ROX knows, the words it comes from, and a button to forget it, which asks once more. */
import { Trash2 } from "lucide-react";
import { useState } from "react";
import type { Known } from "./useMemory";

const WHO = { user: "You said", rox: "ROX said", result: "From a task" };

type Props = { memory: Known; onForget: () => Promise<void> };

export function MemoryRow({ memory, onForget }: Props) {
  const [asking, setAsking] = useState(false);
  const { content, quote, said_by, times } = memory;

  return (
    <li className="flex flex-wrap items-center gap-x-2 py-2">
      <div className="min-w-0 flex-1 basis-48">
        <p className="text-pretty">{content}</p>
        <p dir="auto" className="line-clamp-2 text-sm text-quiet">
          {quote && `${WHO[said_by]}: “${quote}”`}
          {times > 1 && ` ${times} times`}
        </p>
      </div>
      {asking ? (
        <div className="flex flex-wrap items-center text-sm font-medium">
          <p className="basis-full font-normal text-pretty text-quiet">
            ROX also takes it out of its summaries, suggestions and this
            conversation. Your activity and audit log stay.
          </p>
          <button
            type="button"
            onClick={() => setAsking(false)}
            className="h-11 cursor-pointer rounded-full px-4 text-quiet hover:bg-black/5"
          >
            Keep
          </button>
          <button
            type="button"
            onClick={async () => {
              await onForget();
              setAsking(false);
            }}
            className="h-11 cursor-pointer rounded-full px-4 text-red-700 hover:bg-red-50"
          >
            Forget
          </button>
        </div>
      ) : (
        <button
          type="button"
          aria-label={`Forget: ${content}`}
          onClick={() => setAsking(true)}
          className="grid size-11 cursor-pointer place-items-center rounded-full text-quiet transition-colors hover:bg-black/5 hover:text-foreground"
        >
          <Trash2 className="size-4.5" strokeWidth={1.75} aria-hidden />
        </button>
      )}
    </li>
  );
}
