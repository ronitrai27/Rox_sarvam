/** Puts the face on its canvas and connects it to a call. Gives back what to show and what the buttons do. */
import { type RefObject, useEffect, useRef, useState } from "react";
import { createFace } from "@/modules/face/createFace";
import { type Call, createCall, NO_CALL } from "./createCall";

export function useAgent(canvas: RefObject<HTMLCanvasElement | null>) {
  const [view, setView] = useState(NO_CALL);
  const [faceless, setFaceless] = useState(false);
  const call = useRef<Call>(null);
  const microphone = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!canvas.current) return;
    const face = createFace(canvas.current);
    setFaceless(!face);
    call.current = createCall(face, setView, (level) => {
      if (microphone.current) microphone.current.style.scale = `1 ${level}`;
    });
    return () => {
      call.current?.remove();
      face?.remove();
    };
  }, [canvas]);

  return { view, faceless, call, microphone };
}
