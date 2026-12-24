/** One endless row of app logos on white tiles. It is only decoration, so screen readers skip it. */
import Image from "next/image";
import type { App } from "./apps";

const COPIES = ["a", "b", "c", "d"];

export function Marquee({ apps, reverse }: { apps: App[]; reverse?: boolean }) {
  return (
    <div className="marquee relative" aria-hidden>
      <div
        className={`marquee-track flex w-max ${reverse ? "marquee-reverse" : ""}`}
      >
        {COPIES.map((copy) =>
          apps.map((app) => (
            <div
              key={copy + app.name}
              className="mr-4 grid size-12 place-items-center rounded-2xl bg-white shadow-md shadow-black/10"
            >
              <Image
                src={app.logo}
                alt=""
                width={28}
                height={28}
                className="size-7 rounded-md object-contain"
              />
            </div>
          )),
        )}
      </div>
    </div>
  );
}
