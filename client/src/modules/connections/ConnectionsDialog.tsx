/** The connections dialog: app logos drifting over a calm lake, and every app with its Connect button below. */
import Image from "next/image";
import lake from "@/modules/auth/lake.webp";
import { Dialog } from "@/modules/brand/Dialog";
import { LoadingCreature } from "@/modules/brand/Loader";
import { AppRow } from "./AppRow";
import { APPS } from "./apps";
import { Marquee } from "./Marquee";
import { useConnections } from "./useConnections";

export function ConnectionsDialog({ onClose }: { onClose: () => void }) {
  const { connected, busy, problem, load, connect, disconnect } =
    useConnections();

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
        {problem && (
          <p role="alert" className="mt-3 text-sm text-red-700">
            {problem}{" "}
            {!connected && (
              <button
                type="button"
                onClick={load}
                className="cursor-pointer font-medium underline"
              >
                Try again
              </button>
            )}
          </p>
        )}
        <div className="relative mt-3">
          {!connected && !problem && (
            <div className="absolute inset-0 grid place-items-center">
              <LoadingCreature />
            </div>
          )}
          <ul
            className={`grid gap-x-8 md:grid-cols-2 ${connected ? "" : "invisible"}`}
          >
            {APPS.map((app) => (
              <AppRow
                key={app.name}
                app={app}
                connected={Boolean(app.slug && connected?.includes(app.slug))}
                busy={Boolean(app.slug) && busy === app.slug}
                disabled={Boolean(busy)}
                onConnect={connect}
                onDisconnect={disconnect}
              />
            ))}
          </ul>
        </div>
      </div>
    </Dialog>
  );
}
