/** The keys that start and end a call. */
import { useEffect, useState } from "react";
import { TALK_KEY } from "@/modules/call/useTalkKey";
import { Title } from "./Title";

export function Shortcuts() {
  const [alt, setAlt] = useState("Alt");

  useEffect(() => {
    if (/Mac|iPhone|iPad/.test(navigator.userAgent)) setAlt("⌥ Option");
  }, []);

  return (
    <>
      <Title name="Shortcuts">Talk to ROX without touching the mouse.</Title>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 ring-1 ring-black/10">
        <div>
          <p className="font-medium">Start talking</p>
          <p className="text-sm text-quiet">
            Press it on the home page. Press it again to end the call.
          </p>
        </div>
        <p className="flex items-center gap-1.5">
          <Key>{alt}</Key>
          <span className="text-quiet">+</span>
          <Key>{TALK_KEY}</Key>
        </p>
      </div>
    </>
  );
}

function Key({ children }: { children: string }) {
  return (
    <kbd className="grid h-10 min-w-10 place-items-center rounded-lg bg-stone-50 px-3 font-sans text-sm font-semibold shadow-[0_2px_0_rgb(0_0_0/0.12)] ring-1 ring-black/10">
      {children}
    </kbd>
  );
}
