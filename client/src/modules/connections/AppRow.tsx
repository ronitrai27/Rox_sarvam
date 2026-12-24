/** One app in the dialog: its logo, its name and its Connect button. The button answers "Coming soon". */
import Image from "next/image";
import { useState } from "react";
import type { App } from "./apps";

export function AppRow({ app }: { app: App }) {
  const [asked, setAsked] = useState(false);

  return (
    <li className="flex h-12 items-center gap-3">
      <Image
        src={app.logo}
        alt=""
        width={28}
        height={28}
        className="size-7 rounded-md object-contain"
      />
      <span className="min-w-0 flex-1 truncate text-sm font-medium">
        {app.name}
      </span>
      <button
        type="button"
        aria-label={asked ? undefined : `Connect ${app.name}`}
        disabled={asked}
        onClick={() => setAsked(true)}
        className="h-10 cursor-pointer rounded-full bg-black/5 px-4 text-sm font-medium transition-colors hover:bg-black/10 disabled:cursor-default disabled:bg-transparent disabled:px-0 disabled:text-quiet"
      >
        {asked ? "Coming soon" : "Connect"}
      </button>
    </li>
  );
}
