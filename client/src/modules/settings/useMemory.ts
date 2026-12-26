/** What ROX knows about the user. While it is learning or dreaming, this looks again every few seconds. */
import { useCallback, useEffect, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";
import { lookAgain } from "@/modules/suggestions/useSuggestions";

export type Known = {
  id: string;
  kind: "fact" | "preference" | "habit" | "goal" | "outcome";
  content: string;
  quote: string;
  said_by: "user" | "rox" | "result";
  times: number;
  at: number;
};

export type Episode = {
  id: string;
  kind: "call" | "job" | "dream";
  title: string;
  summary: string;
  at: number;
};

type Memory = {
  memories: Known[];
  episodes: Episode[];
  busy: boolean;
  cleaning: boolean;
  later: number;
  missed: number;
};

const LOOK_AGAIN_MS = 3000;

export function useMemory() {
  const [memory, setMemory] = useState<Memory>();
  const [problem, setProblem] = useState<string>();
  const busy = memory?.busy ?? false;

  const attempt = useCallback(async (work: () => Promise<unknown>) => {
    setProblem(undefined);
    try {
      await work();
      const answer = await gateway("GET", "/v1/memory", {});
      setMemory(await answer.json());
    } catch (error) {
      setProblem(
        error instanceof Problem ? error.message : "Something went wrong.",
      );
    }
  }, []);

  const load = useCallback(() => attempt(async () => {}), [attempt]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(load, LOOK_AGAIN_MS);
    return () => {
      clearInterval(timer);
      lookAgain();
    };
  }, [busy, load]);

  const forget = async (id: string) => {
    await attempt(() => gateway("DELETE", `/v1/memory/${id}`, {}));
    lookAgain();
  };
  const retry = () => attempt(() => gateway("POST", "/v1/memory/retry", {}));
  const dream = () =>
    attempt(() =>
      gateway("POST", "/v1/dreams", {
        problems: { 409: "Nothing new has happened since the last dream." },
      }),
    );

  return { memory, problem, load, forget, retry, dream };
}
