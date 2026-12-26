/** The table. A phone shows what happened and when; wider screens add who, the action, and the app. */
import { Eye } from "lucide-react";
import type { User } from "@/lib/auth";
import { AppName } from "./AppName";
import { Badge } from "./Badge";
import type { Line } from "./types";
import { day, time } from "./when";

type Props = { lines: Line[]; user: User; onOpen: (line: Line) => void };

const head = "sticky top-0 z-1 bg-stone-50 px-4 py-3 text-left font-medium";

export function AuditTable({ lines, user, onOpen }: Props) {
  const email = user.isAnonymous ? "Not signed up" : user.email;

  return (
    <table className="w-full table-fixed text-sm">
      <thead className="text-xs text-quiet">
        <tr>
          <th className={`${head} hidden w-52 md:table-cell`}>User</th>
          <th className={`${head} hidden w-32 md:table-cell`}>Action</th>
          <th className={head}>What happened</th>
          <th className={`${head} hidden w-40 xl:table-cell`}>App</th>
          <th className={`${head} w-28 md:w-32`}>Date and time</th>
          <th className={`${head} w-14 md:w-20`}>
            <span className="sr-only">Details</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <tr
            key={line.id}
            className="border-t border-black/5 hover:bg-black/[0.015]"
          >
            <td className="hidden px-4 py-3 md:table-cell">
              <p className="truncate font-medium">
                {line.who === "You" ? user.name : "ROX"}
              </p>
              <p className="truncate text-quiet">
                {line.who === "You" ? email : "Your agent"}
              </p>
            </td>
            <td className="hidden px-4 py-3 md:table-cell">
              <Badge action={line.action} />
            </td>
            <td className="px-4 py-3">
              <p className="mb-1.5 flex items-center gap-2 md:hidden">
                <Badge action={line.action} />
                <span className="text-quiet">{line.who}</span>
              </p>
              <p className="font-medium text-pretty wrap-break-word">
                {line.what}
              </p>
              {line.task && <p className="truncate text-quiet">{line.task}</p>}
            </td>
            <td className="hidden px-4 py-3 xl:table-cell">
              <AppName slug={line.app} />
            </td>
            <td className="px-4 py-3 whitespace-nowrap tabular-nums">
              <p className="font-medium">{day(line.at)}</p>
              <p className="text-quiet">{time(line.at)}</p>
            </td>
            <td className="pr-3 text-right md:pr-4">
              <button
                type="button"
                aria-label={`Details of: ${line.what}`}
                onClick={() => onOpen(line)}
                className="inline-grid size-11 cursor-pointer place-items-center rounded-full text-quiet transition-colors hover:bg-black/5 hover:text-foreground"
              >
                <Eye className="size-5" strokeWidth={1.75} aria-hidden />
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
