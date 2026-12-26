/** The kind of action as a small coloured pill. */
import { COLORS } from "./types";

export function Badge({ action }: { action: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ${COLORS[action] ?? COLORS.Settings}`}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden />
      {action}
    </span>
  );
}
