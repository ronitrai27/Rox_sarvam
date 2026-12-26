/** What ROX offers to do next. A tap starts it as a background job. Someone else can ask for a fresh look with `lookAgain`. */
import { useCallback, useEffect, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";

export type Suggestion = {
  id: string;
  title: string;
  task: string;
  why: string;
};

const CHANGED = "rox-suggestions-changed";

export const lookAgain = () => window.dispatchEvent(new Event(CHANGED));

export function useSuggestions() {
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [starting, setStarting] = useState<string>();
  const [problem, setProblem] = useState<string>();

  const load = useCallback(async () => {
    try {
      const answer = await gateway("GET", "/v1/suggestions", {});
      setSuggestions(await answer.json());
    } catch {
      setSuggestions((before) => before);
    }
  }, []);

  useEffect(() => {
    load();
    window.addEventListener("focus", load);
    window.addEventListener(CHANGED, load);
    return () => {
      window.removeEventListener("focus", load);
      window.removeEventListener(CHANGED, load);
    };
  }, [load]);

  async function start({ id }: Suggestion) {
    setStarting(id);
    setProblem(undefined);
    try {
      const problems = {
        409: "ROX is busy with other tasks. Try again when one is done.",
        410: "This one was already started.",
      };
      await gateway("POST", `/v1/suggestions/${id}/start`, { problems });
      setSuggestions((before) => before.filter((one) => one.id !== id));
    } catch (error) {
      setProblem(
        error instanceof Problem ? error.message : "That did not work.",
      );
    }
    setStarting(undefined);
  }

  return { suggestions, starting, problem, start };
}
