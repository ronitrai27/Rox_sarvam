/** One round icon in the menu, a link to a page or a button. Its name appears beside it on hover and on keyboard focus. */
import type { LucideIcon } from "lucide-react";
import Link from "next/link";

type Props = {
  name: string;
  icon: LucideIcon;
  href?: string;
  current?: boolean;
  onClick?: () => void;
};

const style =
  "peer grid size-11 cursor-pointer place-items-center rounded-full text-white/75 transition-colors hover:bg-white/15 hover:text-white aria-[current=page]:bg-white/20 aria-[current=page]:text-white";

export function DockItem(props: Props) {
  const { name, icon: Icon, href, current, onClick } = props;
  const icon = <Icon className="size-5" strokeWidth={1.75} aria-hidden />;

  return (
    <li className="relative">
      {href ? (
        <Link
          href={href}
          aria-label={name}
          aria-current={current ? "page" : undefined}
          className={style}
        >
          {icon}
        </Link>
      ) : (
        <button
          type="button"
          aria-label={name}
          aria-disabled={!onClick}
          onClick={onClick}
          className={style}
        >
          {icon}
        </button>
      )}
      <span
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-full ml-4 -translate-x-1 -translate-y-1/2 rounded-full bg-foreground px-3 py-1.5 text-sm font-medium whitespace-nowrap text-white opacity-0 transition peer-hover:translate-x-0 peer-hover:opacity-100 peer-focus-visible:translate-x-0 peer-focus-visible:opacity-100 motion-reduce:transition-none"
      >
        {name}
      </span>
    </li>
  );
}
