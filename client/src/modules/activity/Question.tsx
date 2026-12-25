/** Something that leaves the building: exactly what will be sent, with Yes and No. The gateway sends nothing without the yes. */
import { useEffect, useRef, useState } from "react";
import { StepIcon } from "./StepIcon";
import type { Step } from "./types";

type Props = {
  step: Step;
  onAnswer: (yes: boolean) => Promise<boolean>;
};

const button =
  "h-11 flex-1 cursor-pointer rounded-full font-medium transition-colors disabled:cursor-default disabled:opacity-50";

export function Question({ step, onAnswer }: Props) {
  const [answered, setAnswered] = useState(false);
  const card = useRef<HTMLDivElement>(null);

  useEffect(() => {
    card.current?.scrollIntoView({ block: "nearest" });
  }, []);

  async function answer(yes: boolean) {
    setAnswered(true);
    if (!(await onAnswer(yes))) setAnswered(false);
  }

  return (
    <div ref={card} className="mt-1 mb-2 flex scroll-my-3 gap-3">
      <StepIcon step={step} />
      <div className="min-w-0 flex-1 rounded-2xl p-4 text-sm ring-2 ring-coral">
        <p className="text-base font-semibold">{step.title}?</p>
        <dl className="mt-3 space-y-2.5 wrap-anywhere">
          {Object.entries(step.args ?? {}).map(([name, value]) => (
            <div key={name}>
              <dt className="text-quiet">{readable(name)}</dt>
              <dd className="max-h-48 overflow-y-auto whitespace-pre-line">
                {typeof value === "string" ? value : JSON.stringify(value)}
              </dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 flex gap-2">
          <button
            type="button"
            disabled={answered}
            onClick={() => answer(true)}
            className={`${button} bg-foreground text-white hover:bg-black/80`}
          >
            Yes
          </button>
          <button
            type="button"
            disabled={answered}
            onClick={() => answer(false)}
            className={`${button} bg-black/5 hover:bg-black/10`}
          >
            No
          </button>
        </div>
      </div>
    </div>
  );
}

function readable(name: string) {
  const words = name.replaceAll("_", " ");
  return words[0].toUpperCase() + words.slice(1);
}
