/** What ROX knows about the user, in groups, with a way to forget each thing. Below it: the last dream, and what happened lately. */
import { Brain, Moon } from "lucide-react";
import { MemoryRow } from "./MemoryRow";
import { Title } from "./Title";
import { useMemory } from "./useMemory";
import { Waiting } from "./Waiting";

const GROUPS = [
  { kind: "fact", name: "About you" },
  { kind: "preference", name: "How you like things" },
  { kind: "habit", name: "What you often do" },
  { kind: "goal", name: "What you want or put off" },
  { kind: "outcome", name: "What was done" },
];

const day = (at: number) =>
  new Date(at).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

const count = (many: number) =>
  many === 1 ? "1 call or task" : `${many} calls and tasks`;

export function Memory() {
  const { memory, problem, load, forget, retry, dream } = useMemory();
  const dreamt = memory?.episodes.find(({ kind }) => kind === "dream");
  const lately = memory?.episodes.filter(({ kind }) => kind !== "dream") ?? [];

  return (
    <>
      <Title name="Memory">
        What ROX knows about you. It learns after a call or a task, and tidies
        up every night.
      </Title>
      {!memory ? (
        <Waiting problem={problem} load={load} />
      ) : (
        <>
          <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl bg-stone-50 p-4">
            <Moon
              className="size-5 shrink-0 text-coral"
              strokeWidth={1.75}
              aria-hidden
            />
            <p className="min-w-0 flex-1 basis-48 text-sm text-pretty text-quiet">
              {dreamt
                ? `${day(dreamt.at)}: ${dreamt.summary}`
                : "At midnight in India, ROX dreams: it tidies its memory and suggests what to do next."}
            </p>
            <button
              type="button"
              disabled={memory.busy}
              onClick={dream}
              className="h-11 cursor-pointer rounded-full bg-black/5 px-5 text-sm font-medium transition-colors hover:bg-black/10 disabled:cursor-default disabled:opacity-50"
            >
              {memory.cleaning
                ? "Forgetting…"
                : memory.busy
                  ? "Learning…"
                  : "Dream now"}
            </button>
          </div>
          {problem && (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {problem}
            </p>
          )}
          {memory.missed > 0 && (
            <p className="mt-3 text-sm text-pretty text-quiet">
              ROX could not learn from {count(memory.missed)} yet. The words are
              safe.{" "}
              <button
                type="button"
                onClick={retry}
                className="cursor-pointer font-medium text-foreground underline"
              >
                Try now
              </button>
            </p>
          )}
          {memory.later > 0 && (
            <p className="mt-3 text-sm text-pretty text-quiet">
              {count(memory.later)} still waiting to be learned. Nothing is
              lost.
            </p>
          )}
          {memory.memories.length === 0 && (
            <div className="mt-3 grid justify-items-center gap-3 px-5 py-10 text-center">
              <Brain
                className="size-7 text-quiet"
                strokeWidth={1.5}
                aria-hidden
              />
              <p className="text-sm text-pretty text-quiet">
                Nothing here yet. Talk to ROX, and what matters shows up a
                moment after the call.
              </p>
            </div>
          )}
          {GROUPS.map(({ kind, name }) => {
            const known = memory.memories.filter((one) => one.kind === kind);
            if (known.length === 0) return null;
            return (
              <section key={kind} className="mt-6">
                <h4 className="text-sm font-medium text-quiet">{name}</h4>
                <ul className="mt-1 divide-y divide-black/5">
                  {known.map((one) => (
                    <MemoryRow
                      key={one.id}
                      memory={one}
                      onForget={() => forget(one.id)}
                    />
                  ))}
                </ul>
              </section>
            );
          })}
          {lately.length > 0 && (
            <section className="mt-6">
              <h4 className="text-sm font-medium text-quiet">
                What happened lately
              </h4>
              <ul className="mt-2 grid gap-3">
                {lately.map(({ id, title, summary, at }) => (
                  <li key={id} className="text-sm text-pretty">
                    <span className="font-medium">{title}</span>
                    <span className="text-quiet">, {day(at)}. </span>
                    {summary}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </>
  );
}
