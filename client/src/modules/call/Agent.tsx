/** ROX on the page: the face behind everything, the tasks, the words of the call, and the buttons. */
"use client";

import { useRef, useState } from "react";
import { Captions } from "./Captions";
import { Controls } from "./Controls";
import { TaskList } from "./TaskList";
import { useAgent } from "./useAgent";

export function Agent({ signedIn }: { signedIn: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [language, setLanguage] = useState("auto");
  const { view, faceless, call, microphone } = useAgent(canvas);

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
        className="fixed inset-0 size-full"
      />
      <TaskList
        tasks={view.tasks}
        onDecide={(task, yes) => call.current?.decide(task, yes)}
      />
      <div className="pointer-events-none fixed inset-x-0 top-[58%] bottom-0 flex flex-col items-center gap-4 px-5 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {faceless && (
          <p className="text-quiet">
            Turn on hardware acceleration in your browser to see ROX.
          </p>
        )}
        <Captions {...view} />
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
