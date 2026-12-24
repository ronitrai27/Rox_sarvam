/** The connections dialog: app logos drifting over a calm lake, and every app with its Connect button below. */
import Image from "next/image";
import lake from "@/modules/auth/lake.webp";
import { Dialog } from "@/modules/brand/Dialog";
import { AppRow } from "./AppRow";
import { APPS } from "./apps";
import { Marquee } from "./Marquee";

export function ConnectionsDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog
      titleId="connections-title"
      onClose={onClose}
      className="flex max-h-[min(36rem,calc(100dvh-2rem))] w-[min(40rem,calc(100vw-2rem))] flex-col"
    >
      <div className="relative flex h-36 shrink-0 flex-col justify-center gap-3 overflow-hidden">
        <Image
          src={lake}
          alt=""
          fill
          sizes="(min-width: 42rem) 40rem, 100vw"
          className="object-cover"
        />
        <Marquee apps={APPS.slice(0, 6)} />
        <Marquee apps={APPS.slice(6)} reverse />
      </div>

      <div className="overflow-y-auto px-5 [scrollbar-width:thin] pt-5 pb-5 md:px-6">
        <h2
          id="connections-title"
          className="text-xl font-semibold tracking-tight"
        >
          Connect your apps
        </h2>
        <p className="mt-0.5 text-sm text-pretty text-quiet">
          Choose where ROX can work for you.
        </p>
        <ul className="mt-3 grid gap-x-8 md:grid-cols-2">
          {APPS.map((app) => (
            <AppRow key={app.name} app={app} />
          ))}
        </ul>
      </div>
    </Dialog>
  );
}
