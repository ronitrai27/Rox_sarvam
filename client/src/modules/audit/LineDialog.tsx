/** Everything that was saved about one line: when, who, and every detail. */
import { Dialog } from "@/modules/brand/Dialog";
import { AppName } from "./AppName";
import { Badge } from "./Badge";
import type { Line } from "./types";
import { day, time } from "./when";

const HIDDEN = ["call", "doing", "app"];
const NAMES: Record<string, string> = { ms: "Milliseconds", args: "Input" };

export function LineDialog({
  line,
  onClose,
}: {
  line: Line;
  onClose: () => void;
}) {
  const details = Object.entries(line.data).filter(
    ([name, value]) => !HIDDEN.includes(name) && value !== null && value !== "",
  );

  return (
    <Dialog
      titleId="line-title"
      onClose={onClose}
      className="flex max-h-[min(44rem,calc(100dvh-2rem))] w-[min(40rem,calc(100vw-2rem))] flex-col"
    >
      <header className="shrink-0 py-5 pr-16 pl-5 md:pl-6">
        <h2 id="line-title" className="text-lg font-semibold text-pretty">
          {line.what}
        </h2>
        {line.task && <p className="text-sm text-quiet">{line.task}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          <Badge action={line.action} />
          <span>{line.who}</span>
          <AppName slug={line.app} />
          <span className="text-quiet tabular-nums">
            {day(line.at)}, {time(line.at)}
          </span>
        </div>
      </header>
      <dl className="overflow-y-auto border-t border-black/5 px-5 pb-5 text-sm [scrollbar-width:thin] md:px-6">
        {details.length === 0 && (
          <p className="pt-4 text-quiet">There are no more details.</p>
        )}
        {details.map(([name, value]) => (
          <div key={name} className="pt-4">
            <dt className="text-xs font-medium text-quiet first-letter:uppercase">
              {NAMES[name] ?? name.replaceAll("_", " ")}
            </dt>
            <dd className="mt-1 whitespace-pre-wrap wrap-anywhere">
              {typeof value === "object"
                ? JSON.stringify(value, null, 2)
                : String(value)}
            </dd>
          </div>
        ))}
      </dl>
    </Dialog>
  );
}
