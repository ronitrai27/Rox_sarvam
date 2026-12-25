/** Gets the address of the live screen from the gateway, and asks again until the computer is there or after the picture is lost. */
import { useEffect, useRef, useState } from "react";
import { gateway } from "@/lib/gateway";

const TRY_AGAIN_MS = 1500;

export function useLiveScreen(job: string, active: boolean) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [url, setUrl] = useState("");
  const [live, setLive] = useState(false);

  useEffect(() => {
    if (!active || url) return;
    const stop = new AbortController();
    let again: ReturnType<typeof setTimeout>;

    async function find() {
      try {
        const answer = await gateway("GET", `/v1/jobs/${job}/computer`, {
          signal: stop.signal,
        });
        setUrl((await answer.json()).url);
      } catch {
        if (!stop.signal.aborted) again = setTimeout(find, TRY_AGAIN_MS);
      }
    }
    again = setTimeout(find, 0);
    return () => {
      stop.abort();
      clearTimeout(again);
    };
  }, [job, active, url]);

  useEffect(() => {
    let again: ReturnType<typeof setTimeout>;
    function hear({ source, data }: MessageEvent) {
      if (!source || source !== frame.current?.contentWindow) return;
      if (data?.rox === "live") setLive(true);
      if (data?.rox === "gone") {
        setLive(false);
        again = setTimeout(() => setUrl(""), TRY_AGAIN_MS);
      }
    }
    window.addEventListener("message", hear);
    return () => {
      window.removeEventListener("message", hear);
      clearTimeout(again);
    };
  }, []);

  return { frame, url, live };
}
