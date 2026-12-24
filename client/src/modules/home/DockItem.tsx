/** One round icon in the menu. Its name appears beside it on hover and on keyboard focus. */
import type { LucideIcon } from "lucide-react";

type Props = {
  name: string;
  icon: LucideIcon;
  current?: boolean;
  onClick?: () => void;
};

export function DockItem({ name, icon: Icon, current, onClick }: Props) {
  return (
    <li className="relative">
      <button
        type="button"
        aria-label={name}
        aria-current={current ? "page" : undefined}
        aria-disabled={!current && !onClick}
        onClick={onClick}
        className="peer grid size-11 cursor-pointer place-items-center rounded-full text-white/75 transition-colors hover:bg-white/15 hover:text-white aria-[current=page]:bg-white/20 aria-[current=page]:text-white"
      >
        <Icon className="size-5" strokeWidth={1.75} aria-hidden />
      </button>
      <span
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-full ml-4 -translate-x-1 -translate-y-1/2 rounded-full bg-foreground px-3 py-1.5 text-sm font-medium whitespace-nowrap text-white opacity-0 transition peer-hover:translate-x-0 peer-hover:opacity-100 peer-focus-visible:translate-x-0 peer-focus-visible:opacity-100 motion-reduce:transition-none"
      >
        {name}
      </span>
    </li>
  );
}
