/** ROX on the page: the face behind everything, the panel with its work, the words of the call, and the buttons. */
"use client";

import { useEffect, useRef, useState } from "react";
import { ActivityPanel } from "@/modules/activity/ActivityPanel";
import { Computer } from "@/modules/activity/Computer";
import { useActivity } from "@/modules/activity/useActivity";
import { Suggestions } from "@/modules/suggestions/Suggestions";
import { Captions } from "./Captions";
import { Controls } from "./Controls";
import { useAgent } from "./useAgent";
import { useTalkKey } from "./useTalkKey";

export function Agent({ signedIn }: { signedIn: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [language, setLanguage] = useState("auto");
  const { view, faceless, call, microphone } = useAgent(canvas);
  const activity = useActivity(signedIn);
  const working = activity.jobs.some((job) => job.state === "running");
  const besidePanel =
    signedIn && activity.open ? "lg:w-[calc(100%-26.75rem)]" : "";

  useEffect(() => call.current?.setWorking(working), [call, working]);

  useTalkKey(() => {
    if (view.status === "on") call.current?.stop();
    else if (signedIn && view.status === "off") call.current?.start(language);
  });

  function changeLanguage(code: string) {
    setLanguage(code);
    call.current?.speakIn(code);
  }

  return (
    <main>
      <canvas
        ref={canvas}
        role="img"
        aria-label="ROX"
        className={`fixed inset-0 size-full ${besidePanel}`}
      />
      {signedIn && <ActivityPanel {...activity} />}
      {signedIn && <Computer {...activity} />}
      <div
        className={`pointer-events-none fixed top-[58%] bottom-0 left-0 flex w-full flex-col items-center gap-4 px-5 pb-[max(1rem,env(safe-area-inset-bottom))] ${besidePanel}`}
      >
        {faceless && (
          <p className="text-quiet">
            Turn on hardware acceleration in your browser to see ROX.
          </p>
        )}
        <Captions {...view} />
        {signedIn && view.status === "off" && <Suggestions />}
        <Controls
          signedIn={signedIn}
          view={view}
          microphone={microphone}
          language={language}
          onLanguage={changeLanguage}
          onStart={() => call.current?.start(language)}
          onMute={() => call.current?.mute(!view.muted)}
          onEnd={() => call.current?.stop()}
        />
      </div>
    </main>
  );
}
